"""Read session quotes on demand from daily TCGCSV snapshots."""
import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from urllib.request import Request, urlopen

from sorcery import DATA, SETS, TOKENS, key, read, save, load_catalog, catalog, pricing

def edition_groups(data):
    return {group: info["name"] for info in data["sets"].values() if info["name"] in SETS
            for group in info["tcgplayerGroupIds"]}


def fetch(path):
    request = Request("https://tcgcsv.com/" + path,
                      headers={"User-Agent": "sorcery-collection-agent/0.1 (on demand)"})
    with urlopen(request, timeout=45) as response:
        return response.read()


def snapshot(path, stamp):
    filename = DATA / (path.replace("/", "-") + ".json")
    if filename.exists():
        cached = read(filename)
        if cached["stamp"] == stamp:
            return cached["results"]
    rows = json.loads(fetch(path))["results"]
    if not rows:
        raise ValueError(f"Empty snapshot: {path}")
    save(filename, dict(stamp=stamp, results=rows))
    return rows


def regular_ids(data):
    return {(data["sets"][p["set"]]["name"], card["name"]): p["tcgplayerProductId"]
            for card in data["cards"].values() for p in card["printings"]
            if p["finish"] == "Standard" and p["tcgplayerProductId"] is not None}


def extract(cards, groups, stamp, editions, product_ids, field="lowPrice"):
    individual = {}
    by_edition = defaultdict(list)
    for group in groups:
        by_edition[editions[group]].append(group)
    for edition, group_ids in by_edition.items():
        products = []
        prices = []
        for group in group_ids:
            items, quotes = groups[group]
            if any(p["categoryId"] != 77 or p["groupId"] != group for p in items):
                raise ValueError("Unexpected product group")
            products.extend(items)
            prices.extend(quotes)
        normal = defaultdict(list)
        for price in prices:
            if price["subTypeName"] == "Normal":
                normal[price["productId"]].append(price.get(field))
        matches = defaultdict(list)
        for product in products:
            name = product["name"].removesuffix(" (Preconstructed Deck)")
            if key(name) in TOKENS or name not in cards or cards[name][0] != edition:
                continue
            expected = product_ids.get((edition, name))
            if expected is not None and product["productId"] != expected:
                continue
            rarity = cards[name][1]
            label = next((d["value"] for d in product["extendedData"]
                          if d["name"] == "Rarity"), None)
            if edition == "Promo":
                if expected is None:
                    continue
            elif label == "Promo" or (rarity != "Avatar" and rarity != label):
                continue
            matches[name].extend(normal[product["productId"]])
        for name, values in matches.items():
            if len(values) != 1 or values[0] is None:
                continue
            cents = Decimal(str(values[0])) * 100
            if not cents.is_finite() or cents <= 0 or cents != int(cents):
                continue
            individual[name] = int(cents)
    return dict(quotes=individual, priceField=field, stamp=stamp,
                basis=f"TCGCSV Normal {field} {stamp}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", action="append", required=True, choices=SETS)
    requested = parser.parse_args().set
    DATA.mkdir(exist_ok=True)
    stamp = fetch("last-updated.txt").decode().strip()
    age = datetime.now(timezone.utc) - datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z")
    if not timedelta(0) <= age <= timedelta(hours=48):
        raise ValueError("Check snapshot age and local clock")
    data = load_catalog()
    cards = catalog(data)
    editions = edition_groups(data)
    field = pricing()["priceField"]
    editions = {g: name for g, name in editions.items() if name in requested}
    names = {r["groupId"]: r["name"] for r in snapshot("tcgplayer/77/groups", stamp)}
    if any(g not in names or (name != "Promo" and key(names.get(g, "")).replace(".", "") != key(name).replace(".", ""))
           for g, name in editions.items()):
        raise ValueError("Review Sorcery group IDs")
    groups = {g: (snapshot(f"tcgplayer/77/{g}/products", stamp),
                  snapshot(f"tcgplayer/77/{g}/prices", stamp)) for g in editions}
    result = extract(cards, groups, stamp, editions, regular_ids(data), field)
    result["catalogVersion"] = data["metadata"]["catalogVersion"]
    path = DATA / "quotes.json"
    if path.exists():
        previous = read(path)
        if all(previous.get(k) == result[k] for k in ("catalogVersion", "priceField", "stamp")):
            result["quotes"] = {**{n: v for n, v in previous["quotes"].items()
                                   if n in cards and cards[n][0] not in requested},
                                **result["quotes"]}
    save(path, result)
    print(stamp, field, len(result["quotes"]), "individual quotes")


if __name__ == "__main__":
    main()

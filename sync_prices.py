"""Download daily TCGCSV snapshots separately from the offline collection CLI."""
import json
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from urllib.request import Request, urlopen

from sorcery import DATA, SETS, TOKENS, key, read, save

GROUPS = {23336: "Beta", 23588: "Arthurian Legends", 24378: "Dragonlord",
          24471: "Gothic", 24902: "Frost Mage vs Lavamancer"}
EDITIONS = dict(zip(GROUPS, SETS, strict=True))


def fetch(path):
    request = Request("https://tcgcsv.com/" + path,
                      headers={"User-Agent": "sorcery-collection-agent/0.1 (daily local sync)"})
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


def extract(cards, groups, flagged, stamp):
    low, averages, samples = {}, {}, {}
    for group, (products, prices) in groups.items():
        edition = EDITIONS[group]
        normal = defaultdict(list)
        for price in prices:
            if price["subTypeName"] == "Normal":
                normal[price["productId"]].append(price["lowPrice"])
        matches = defaultdict(list)
        for product in products:
            if product["categoryId"] != 77 or product["groupId"] != group:
                raise ValueError("Unexpected product group")
            name = product["name"]
            if key(name) in TOKENS or name not in cards or cards[name][0] != edition:
                continue
            rarity = cards[name][1]
            label = next((d["value"] for d in product["extendedData"]
                          if d["name"] == "Rarity"), None)
            if label == "Promo" or (rarity != "Avatar" and rarity != label):
                continue
            matches[name].extend(normal[product["productId"]])
        buckets = defaultdict(list)
        for name, values in matches.items():
            if len(values) != 1 or values[0] is None:
                continue
            cents = Decimal(str(values[0])) * 100
            if not cents.is_finite() or cents <= 0 or cents != int(cents):
                continue
            rarity = cards[name][1]
            if rarity in ("Ordinary", "Exceptional"):
                buckets[rarity].append(int(cents))
                if rarity == "Ordinary" or name not in flagged:
                    continue
            low[name] = int(cents)
        if not buckets and not any(cards[n][0] == edition for n in low):
            raise ValueError(f"No usable matches for {edition}")
        for rarity, values in buckets.items():
            averages.setdefault(edition, {})[rarity] = (sum(values) + len(values)//2)//len(values)
            samples.setdefault(edition, {})[rarity] = len(values)
    return dict(low=low, averages=averages, samples=samples, stamp=stamp,
                basis=f"TCGCSV Normal Low {stamp}, estimates use matched arithmetic means")


def main():
    stamp = fetch("last-updated.txt").decode().strip()
    age = datetime.now(timezone.utc) - datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z")
    if not timedelta(0) <= age <= timedelta(hours=48):
        raise ValueError("Check snapshot age and local clock")
    cards = read(DATA / "catalog.json")
    config = DATA / "prices.json"
    flagged = read(config).get("flagged", []) if config.exists() else []
    names = {r["groupId"]: r["name"] for r in snapshot("tcgplayer/77/groups", stamp)}
    if any(names.get(g) != name for g, name in GROUPS.items()):
        raise ValueError("Review Sorcery group IDs")
    groups = {g: (snapshot(f"tcgplayer/77/{g}/products", stamp),
                  snapshot(f"tcgplayer/77/{g}/prices", stamp)) for g in GROUPS}
    result = extract(cards, groups, flagged, stamp)
    save(DATA / "quotes.json", result)
    print(stamp, len(result["low"]), "individual quotes", result["samples"])


if __name__ == "__main__":
    main()

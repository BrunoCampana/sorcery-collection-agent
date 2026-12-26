"""Preview or publish a reviewed Sorcery catalog inside the plugin."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

from build_plugin import PLUGIN, SCRIPTS

sys.path.insert(0, str(PLUGIN / SCRIPTS))
import sorcery as s

SOURCE = "https://api.sorcerytcg.com/api/cards"
CACHE = Path("data/build")
GROUPS = {"001": [23335], "002": [23336], "004": [23588], "005": [24378],
          "006": [24471], "008": [24902], "999": [23514, 23778, 24871]}
PROMO_CHANNELS = {23514: "Dust", 24871: "WelcomeKit", 23778: "TeamCovenant"}


def fetch(name, url, offline):
    path = CACHE / name
    if offline:
        return s.read(path)
    request = Request(url, headers={"User-Agent": "sorcery-collection-agent/0.3 catalog build"})
    with urlopen(request, timeout=45) as response:
        data = json.load(response)
    s.save(path, data)
    return data


def product_index(offline):
    base = "https://tcgcsv.com/tcgplayer/77/"
    groups = fetch("groups.json", base + "groups", offline)["results"]
    names = {g["groupId"]: g["name"] for g in groups}
    index = defaultdict(set)
    for code, ids in GROUPS.items():
        for group in ids:
            print(code, group, names[group])
            def rows(kind):
                return fetch(f"{group}{kind}.json", f"{base}{group}/{kind}", offline)["results"]

            finishes = defaultdict(set)
            for price in rows("prices"):
                finishes[price["productId"]].add(price["subTypeName"])
            for product in rows("products"):
                if product["groupId"] != group or product["categoryId"] != 77:
                    raise ValueError("Unexpected product group")
                pid = product["productId"]
                for finish, label in (("Standard", "Normal"), ("Foil", "Foil")):
                    if finishes[pid] != {label}:
                        continue
                    name = product["name"]
                    if finish == "Foil":
                        name = name.removesuffix(" (Foil)")
                    index[code, name, finish, PROMO_CHANNELS.get(group)].add(pid)
    return index


PRINTED_NAMES = {
    ("apprentice_wizard", "WelcomeKit"): "Apurrentice Wizard",
    ("grandmaster_wizard", "WelcomeKit"): "Grandmeowster Wizard",
}


def generate(records, index):
    sets, cards = {}, {}
    seen = set()
    for record in records:
        engine = record["engine"]
        slug, name = record["slug"], record["name"].strip()
        if not slug or not name or slug in cards or not record["printings"]:
            raise ValueError(f"Invalid card: {slug}")
        prints = []
        for item in record["printings"]:
            edition, meta = item["set"], item["meta"]
            code = edition["code"]
            info = dict(name=edition["name"], tcgplayerGroupIds=GROUPS.get(code, []))
            if sets.setdefault(code, info) != info or not code or not info["name"]:
                raise ValueError(f"Invalid edition: {code}")
            if not item["id"] or item["id"] in seen:
                raise ValueError("Invalid printing ID")
            seen.add(item["id"])
            prints.append(dict(id=item["id"], set=code, finish=meta["finish"],
                               product=meta["product"], tcgplayerProductId=None))
        counts = Counter((p["set"], p["finish"]) for p in prints)
        for p in prints:
            code, finish = p["set"], p["finish"]
            channel = p["product"] if code == "999" else None
            printed = PRINTED_NAMES.get((slug, p["product"]))
            if printed:
                p["printedName"] = printed
            product_name = printed or name
            if code == "001" and p["product"] == "PreconstructedDeck":
                product_name += " (Preconstructed Deck)"
            ids = index.get((code, product_name, finish, channel), set())
            if counts[code, finish] == 1 and len(ids) == 1:
                p["tcgplayerProductId"] = next(iter(ids))
        cards[slug] = dict(name=name, type=engine["type"], category=engine["category"],
                           rarity=engine["rarity"], printings=sorted(prints, key=lambda p: p["id"]))
    return dict(sets=sets, cards=cards)


def validate_update(old, result):
    cards = result["cards"]
    previous = old.get("cards", {})
    if previous.keys() - cards.keys() or old.get("sets", {}).keys() - result["sets"].keys():
        raise ValueError("Missing cards or sets. Review the source before migrating.")
    for slug, before in previous.items():
        after = cards[slug]
        missing = {p["id"] for p in before["printings"]} - {p["id"] for p in after["printings"]}
        if before["name"] != after["name"] or missing:
            raise ValueError(f"Review renamed card or lost printings: {slug}")
    active = s.catalog(result)
    if {edition for edition, rarity in active.values()} != set(s.SETS):
        raise ValueError("Incomplete regular catalog")
    if old and s.catalog(old).keys() - active.keys():
        raise ValueError("Previously eligible names lost. Review inventory compatibility.")
    print(len(cards), "cards,", len(active), "playset names")
    for code, edition in result["sets"].items():
        if old.get("sets", {}).get(code) != edition:
            print("Set", code, edition)
    for slug, card in cards.items():
        if previous and previous.get(slug) != card:
            print("Changed" if slug in previous else "New", slug)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="reuse the last downloaded inputs")
    parser.add_argument("--write", metavar="VERSION", help="save the reviewed offline build")
    args = parser.parse_args()
    if args.write and not args.offline:
        parser.error("Preview first, then use --offline --write VERSION")
    CACHE.mkdir(parents=True, exist_ok=True)
    records = fetch("official.json", SOURCE, args.offline)
    result = generate(records, product_index(args.offline))
    old = s.read(s.CATALOG) if s.CATALOG.exists() else {}
    validate_update(old, result)
    if old and all(result[k] == old[k] for k in result):
        print("Catalog unchanged")
        return
    if args.write:
        if args.write == old.get("metadata", {}).get("catalogVersion"):
            parser.error("Choose a new catalog version")
        result["metadata"] = dict(schemaVersion=1, catalogVersion=args.write,
                                  generatedAt=datetime.now(timezone.utc).isoformat(), source=SOURCE)
        s.CATALOG.parent.mkdir(parents=True, exist_ok=True)
        s.atomic(s.CATALOG, (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())


if __name__ == "__main__":
    main()

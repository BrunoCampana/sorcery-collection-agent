"""Plan and record regular Sorcery card acquisitions."""
import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

DATA = Path("data")
SETS = ["Beta", "Arthurian Legends", "Dragonlord", "Gothic", "Frost Mage Vs. Lavamancer"]
TARGET = {"Unique": 1, "Elite": 2, "Exceptional": 4, "Ordinary": 5, "Avatar": 1}


def save(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w",
                                     encoding="utf8") as stream:
        stream.write(json.dumps(content, indent=2, ensure_ascii=False) + "\n")
    os.replace(stream.name, path)


def catalog(cards):
    result = {}
    for card in cards:
        sets = {p["set"]["name"] for p in card["printings"]}
        edition = next((s for s in SETS if s in sets), None)
        if edition:
            engine = card["engine"]
            if not engine["rarity"] and engine["type"] != "Avatar":
                continue
            rarity = engine["rarity"] or engine["type"]
            if rarity not in TARGET:
                raise ValueError(card["name"])
            result[card["name"]] = [edition, rarity]
    if not result:
        raise ValueError("Empty catalog")
    return result


def counts(path, cards):
    names = {name.casefold(): name for name in cards}
    totals = Counter()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames != ["card_name", "quantity"]:
            raise ValueError("Expected card_name,quantity")
        for row in rows:
            raw = row["card_name"].strip()
            name = names.get(raw.casefold())
            qty = int(row["quantity"])
            if not name or qty < 1:
                raise ValueError(f"Review row {rows.line_num}: {raw} ({qty})")
            totals[name] += qty
    return totals


def plan(cards, owned, offer, prices):
    rows = []
    subtotal = 0
    complete = True
    for name, amount in offer.items():
        edition, rarity = cards[name]
        low = prices.get("low", {})
        individual = rarity in ("Unique", "Elite", "Avatar") or (
            rarity == "Exceptional" and name in low)
        cents = (low.get(name) if individual else
                 prices.get("averages", {}).get(edition, {}).get(rarity))
        if cents is not None and (type(cents) is not int or cents < 0):
            raise ValueError(f"Expected nonnegative USD cents for {name}")
        target = TARGET[rarity]
        if rarity == "Exceptional" and individual and cents is not None and cents > 200:
            target = 3
        target = prices.get("targets", {}).get(name, target)
        if type(target) is not int or target < 0:
            raise ValueError(name)
        need = max(0, target - owned.get(name, 0))
        take = need if amount is None else min(amount, need)
        if take and cents is None:
            complete = False
        subtotal += take * (cents or 0)
        rows.append(dict(name=name, edition=edition, rarity=rarity,
                         owned=owned.get(name, 0), target=target, take=take,
                         surplus=None if amount is None else amount-take, unit_cents=cents))
    return dict(rows=rows, subtotal_cents=subtotal,
                total_cents=subtotal if complete else None)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apply(inventory, pending, excluded):
    batch = json.loads(pending.read_text())
    if digest(inventory) != batch["before"]:
        raise ValueError("Inventory changed. Review a fresh plan.")
    excluded = {name.casefold() for name in excluded}
    additions = {r["name"]: r["take"] for r in batch["rows"] if r["take"]}
    if excluded - {name.casefold() for name in additions}:
        raise ValueError("Unknown exclusion")
    totals = Counter(batch["owned"])
    totals.update({n: q for n, q in additions.items() if n.casefold() not in excluded})
    with tempfile.NamedTemporaryFile(mode="w", dir=inventory.parent, newline="",
                                     encoding="utf8", delete=False) as stream:
        writer = csv.writer(stream)
        writer.writerow(["card_name", "quantity"])
        writer.writerows(sorted(totals.items()))
    os.replace(stream.name, inventory)
    pending.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("sync")
    commands.add_parser("plan").add_argument("offer", type=Path)
    commands.add_parser("apply").add_argument("--exclude", action="append", default=[])
    missing = commands.add_parser("missing")
    missing.add_argument("--set", choices=SETS)
    missing.add_argument("--rarity", choices=TARGET)
    args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    cache = DATA / "catalog.json"
    inventory = DATA / "collection.csv"
    pending = DATA / "pending.json"
    if args.action == "sync":
        with urlopen("https://api.sorcerytcg.com/api/cards", timeout=45) as response:
            cards = catalog(json.load(response))
        save(cache, cards)
        print(f"Cached {len(cards)} names")
        return
    if args.action == "apply":
        apply(inventory, pending, set(args.exclude))
        return
    cards = json.loads(cache.read_text())
    before = digest(inventory)
    owned = counts(inventory, cards)
    config = DATA / "prices.json"
    prices = json.loads(config.read_text()) if config.exists() else {}
    if args.action == "plan":
        result = plan(cards, owned, counts(args.offer, cards), prices)
        save(pending, dict(before=before, owned=owned, **result))
    else:
        pool = {n: None for n, (s, r) in sorted(cards.items(), key=lambda p: p[1])
                if (not args.set or s == args.set) and (not args.rarity or r == args.rarity)}
        result = plan(cards, owned, pool, prices)
        result["rows"] = [r for r in result["rows"] if r["take"]]
        for row in result["rows"]:
            del row["surplus"]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

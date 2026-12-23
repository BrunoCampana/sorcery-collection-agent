"""Plan and record regular Sorcery card acquisitions."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import difflib
import fcntl
import hashlib
import io
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

DATA = Path("data")
SETS = ["Beta", "Arthurian Legends", "Dragonlord", "Gothic", "Frost Mage Vs. Lavamancer"]
TARGET = {"Unique": 1, "Elite": 2, "Exceptional": 4, "Ordinary": 5, "Avatar": 1}
TOKENS = {"lance", "skeleton", "footsoldier", "foot soldier", "bruin", "frog", "tawny"}
CURIOSA = ["Card Name", "Card Slug", "Quantity", "Set Name", "Printed At",
           "Product", "Finish", "Notes"]
HEADER = ["card_name", "quantity"]


def key(name):
    return name.strip().casefold()


def atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def save(path, content):
    atomic(path, (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode())


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def catalog(cards):
    result = {}
    seen = set()
    for card in cards:
        name = card["name"].strip()
        if key(name) in TOKENS or key(card["engine"].get("category") or "") == "token":
            continue
        sets = {p["set"]["name"] for p in card["printings"]}
        edition = next((s for s in SETS if s in sets), None)
        if edition:
            engine = card["engine"]
            rarity = "Avatar" if engine["type"] == "Avatar" else engine["rarity"]
            if not rarity:
                continue
            if not name or rarity not in TARGET or key(name) in seen:
                raise ValueError(f"Invalid or duplicate card: {name}")
            seen.add(key(name))
            result[name] = [edition, rarity]
    if not result:
        raise ValueError("Empty catalog")
    return result


def sync(cache):
    with urlopen("https://api.sorcerytcg.com/api/cards", timeout=45) as response:
        refresh_catalog(cache, json.load(response))


def refresh_catalog(cache, records):
    cards = catalog(records)
    tokens = TOKENS | {key(c["name"]) for c in records
                       if key(c["engine"].get("category") or "") == "token"}
    if {s for s, r in cards.values()} != set(SETS):
        raise ValueError("Incomplete catalog")
    if cache.exists() and any(key(n) not in tokens and n not in cards for n in read(cache)):
        raise ValueError("Catalog lost names. Review changes before replacing cache.")
    save(cache, cards)
    save(cache.with_name("tokens.json"), sorted(tokens))
    print(f"Cached {len(cards)} names")


def scan(path, cards, columns=HEADER, filters=(), *, curiosa=False, skipped=None):
    names = {key(n): n for n in cards}
    totals = Counter()
    excluded, unmatched = [], []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        fields = rows.fieldnames or []
        if curiosa and fields != CURIOSA:
            raise ValueError("Unexpected Curiosa headers. Review the export format.")
        required = set(columns) | {field for field, value in filters}
        if (len(set(fields)) != len(fields) or not required.issubset(fields)
                or columns[0] == columns[1] or (columns is HEADER and fields != HEADER)):
            raise ValueError(f"Check CSV headers: {fields}, expected {columns}")
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f"Malformed row {rows.line_num}")
            raw = row[columns[0]].strip()
            if key(raw) in TOKENS and skipped is None:
                continue
            count = row[columns[1]].strip()
            if not count.isdecimal() or int(count) < 1:
                raise ValueError(f"Invalid quantity on row {rows.line_num}")
            item = dict(row=rows.line_num, name=raw, quantity=int(count))
            if key(raw) in TOKENS:
                skipped["tokens"] += int(count)
            elif curiosa and key(row["Finish"]) != "standard":
                excluded.append(dict(item, reason="Finish", value=row["Finish"]))
            elif curiosa and key(row["Set Name"]) not in {key(s) for s in SETS}:
                excluded.append(dict(item, reason="Set Name", value=row["Set Name"]))
            elif any(key(row[f]) != key(v) for f, v in filters):
                excluded.append(item)
            elif key(raw) not in names:
                guesses = difflib.get_close_matches(key(raw), names)
                unmatched.append(dict(item, suggestions=[names[g] for g in guesses]))
            else:
                totals[names[key(raw)]] += int(count)
    return totals, excluded, unmatched


def counts(path, cards):
    totals, _, errors = scan(path, cards)
    if errors:
        raise ValueError(f"Review unknown names: {errors}")
    return totals


def amount(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"Expected nonnegative integer for {name}")
    return value


def money(cents):
    return None if cents is None else f"${cents // 100}.{cents % 100:02d}"


def report(rows, priced):
    result = dict(rows=rows, unresolved=[r["name"] for r in rows if r["take"] is None])
    if priced:
        missing = [r["name"] for r in rows if r["take"] and r["unit_cents"] is None]
        subtotal = sum(r["line_cents"] for r in rows if r.get("line_cents") is not None)
        total = None if missing or result["unresolved"] else subtotal
        result.update(unpriced=missing, subtotal_cents=subtotal, total_cents=total,
                      subtotal_usd=money(subtotal), total_usd=money(total))
    return result


def plan(cards, owned, offer, prices, *, priced=True, sealed=False):
    rows = []
    flagged = prices.get("flagged", [])
    if not isinstance(flagged, list):
        raise ValueError("Expected a list of flagged Exceptionals")
    for n in flagged:
        if key(n) in TOKENS:
            continue
        if n not in cards or cards[n][1] != "Exceptional":
            raise ValueError(f"Review flagged Exceptional: {n}")
    cache = prices.get("_cache", {})
    stale = False
    if cache.get("stamp"):
        stamp = datetime.strptime(cache["stamp"], "%Y-%m-%dT%H:%M:%S%z")
        stale = not timedelta(0) <= datetime.now(timezone.utc) - stamp <= timedelta(hours=48)
    for name, count in offer.items():
        if key(name) in TOKENS:
            continue
        edition, rarity = cards[name]
        have = owned.get(name, 0)
        special = name in flagged
        individual = special or rarity in ("Unique", "Elite", "Avatar")
        override = prices.get("targets", {}).get(name)
        target = TARGET[rarity] if override is None else amount(override, name)
        cents = None
        from_cache = False
        source = "manual Low" if individual else "set average"
        if (priced and have < target) or (special and override is None and have < 4):
            if individual:
                cents = prices.get("low", {}).get(name)
            else:
                cents = prices.get("averages", {}).get(edition, {}).get(rarity)
            if cents is None:
                from_cache = True
                if individual:
                    cents = cache.get("low", {}).get(name)
                else:
                    cents = cache.get("averages", {}).get(edition, {}).get(rarity)
                source = cache.get("basis", "unavailable")
            if cents is not None:
                amount(cents, name)
            if special and override is None:
                target = None if cents is None else (3 if cents > 200 else 4)
        take = None
        if target is not None:
            take = max(0, target - have)
            if count is not None:
                take = min(take, count)
        row = dict(name=name, edition=edition, rarity=rarity, owned=have,
                   target=target, take=take)
        if count is not None:
            row.update(offered=count, surplus=None if take is None else count - take)
        if sealed and take is not None:
            binder = int(have == 0 and take > 0)
            row.update(binder=binder, boxes=take-binder, resell=count-take)
        if special and not priced and cents is not None:
            row.update(threshold_cents=cents, source=source)
        if priced:
            line = cents * take if cents is not None and take else None
            row.update(unit_cents=cents, line_cents=line, unit_usd=money(cents),
                       line_usd=money(line), estimated=not individual,
                       source=source if cents is not None else None)
        if cents is not None and (cents == 0 or cents >= 100000 or (from_cache and stale)):
            row["review_quote"] = True
        rows.append(row)
    return report(rows, priced)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def replace_inventory(inventory, before, totals, cards):
    if digest(inventory) != before:
        raise ValueError("Inventory changed. Review a fresh plan.")
    if any(n not in cards or key(n) in TOKENS or type(q) is not int or q < 1
           for n, q in totals.items()):
        raise ValueError("Invalid planned inventory. Review a fresh plan.")
    if before:
        backup = inventory.with_name(f"collection-{before}.bak")
        atomic(backup, inventory.read_bytes())
        if digest(backup) != before:
            raise ValueError("Backup mismatch")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(HEADER)
    writer.writerows(sorted(totals.items()))
    if digest(inventory) != before:
        raise ValueError("Inventory changed during backup")
    atomic(inventory, output.getvalue().encode())
    if counts(inventory, cards) != totals:
        raise ValueError("Verification failed. Reconcile inventory and backup before retrying.")


def apply(inventory, pending, excluded, cards=None, *, preview=False):
    batch = read(pending)
    if batch.get("mode") == "import":
        raise ValueError("Use confirm-import")
    if cards is not None and batch.get("mode") not in ("offer", "sealed"):
        raise ValueError("Legacy plan. Review and replan before applying.")
    cards = cards if cards is not None else set(batch["owned"]) | {r["name"] for r in batch["rows"]}
    if digest(inventory) != batch["before"]:
        raise ValueError("Inventory changed. Review a fresh plan.")
    totals = counts(inventory, cards)
    if totals != batch["owned"]:
        raise ValueError("Inventory does not match plan")
    excluded = {key(n) for n in excluded}
    if excluded - {key(r["name"]) for r in batch["rows"] if r["take"] != 0}:
        raise ValueError("Unknown exclusion")
    rows = [r for r in batch["rows"] if key(r["name"]) not in excluded]
    if any(r["take"] is None for r in rows):
        raise ValueError("Resolve flagged quotes or exclude unresolved cards")
    for row in rows:
        if (type(row["take"]) is not int or row["take"] < 0
                or row["take"] > row["offered"]
                or row["take"] > max(0, row["target"] - totals.get(row["name"], 0))):
            raise ValueError("Invalid planned quantity")
    kept = [r for r in rows if r["take"]]
    result = report(kept, batch.get("mode") != "sealed")
    if kept and not preview:
        totals.update({r["name"]: r["take"] for r in kept})
        replace_inventory(inventory, batch["before"], totals, cards)
    if not preview:
        pending.unlink()
    return result


def completion(cards, owned, prices, edition=None, rarity=None, cost=False):
    pool = {n: None for n, (s, r) in sorted(cards.items())
            if (not edition or edition == s) and (not rarity or rarity == r)}
    result = plan(cards, owned, pool, prices, priced=cost)
    groups = {}
    for row in result.pop("rows"):
        if row["take"]:
            group = groups.setdefault(row["edition"], {}).setdefault(
                row["rarity"], dict(copies=0, rows=[]))
            group["copies"] += row["take"]
            group["rows"].append(row)
    return dict(groups=groups, **result)


def check_source(path):
    if path.suffix.lower() != ".csv" or not path.resolve().is_relative_to(DATA.resolve()):
        raise ValueError("Use a CSV inside data/")
    if path.resolve() == (DATA / "collection.csv").resolve():
        raise ValueError("Keep the source separate from the inventory")


def preview_import(args, cards, inventory, pending):
    check_source(args.source)
    filters = []
    for rule in args.include:
        field, sep, value = rule.partition("=")
        if not sep:
            raise ValueError("Expected FIELD=VALUE")
        filters.append((field, value))
    curiosa = getattr(args, "curiosa", False)
    if curiosa and args.columns:
        raise ValueError("Curiosa uses fixed name and quantity columns")
    columns = ["Card Name", "Quantity"] if curiosa else args.columns or HEADER
    before = digest(inventory)
    old = counts(inventory, cards) if before else Counter()
    skipped = Counter()
    totals, excluded, unmatched = scan(args.source, cards, columns, filters,
                                      curiosa=curiosa, skipped=skipped)
    result = dict(previous=old.total(), accepted=totals.total(), names=len(totals),
                  excluded=excluded, unmatched=unmatched, added=dict(totals-old),
                  removed=dict(old-totals), ready=bool(totals and not unmatched))
    result["ignored_tokens"] = skipped["tokens"]
    result["source_copies"] = (totals.total() + skipped.total()
                               + sum(r["quantity"] for r in excluded + unmatched))
    if result["ready"]:
        save(pending, dict(mode="import", before=before, totals=totals, preview=result))
    return result


def run(args):
    cache = DATA / "catalog.json"
    inventory = DATA / "collection.csv"
    pending = DATA / "pending.json"
    action = args.action
    token_cache = DATA / "tokens.json"
    if token_cache.exists():
        TOKENS.update(read(token_cache))
    if action == "sync":
        return sync(cache)
    if action == "abandon":
        pending.unlink()
        return {"abandoned": True}
    if action == "pending":
        return read(pending)
    if action in ("plan", "init", "import") and pending.exists():
        raise ValueError("Finish or abandon the pending batch first")
    if action == "init":
        with inventory.open("x", encoding="utf8") as stream:
            stream.write("card_name,quantity\n")
        return {"created": str(inventory)}
    cards = {n: pair for n, pair in read(cache).items() if key(n) not in TOKENS}
    if action == "import":
        return preview_import(args, cards, inventory, pending)
    if action == "confirm-import":
        batch = read(pending)
        if batch.get("mode") != "import":
            raise ValueError("Expected a pending import")
        totals = Counter(batch["totals"])
        if totals.keys() - cards.keys():
            raise ValueError("Catalog changed. Review import again.")
        replace_inventory(inventory, batch["before"], totals, cards)
        pending.unlink()
        return {"verified_copies": totals.total()}
    if action == "apply":
        return apply(inventory, pending, args.exclude, cards, preview=getattr(args, "preview", False))
    before = digest(inventory)
    owned = counts(inventory, cards)
    config = DATA / "prices.json"
    prices = read(config) if config.exists() else {}
    quotes = DATA / "quotes.json"
    if quotes.exists():
        prices["_cache"] = read(quotes)
    if action == "missing":
        return completion(cards, owned, prices, args.set, args.rarity, args.cost)
    check_source(args.offer)
    offer = counts(args.offer, cards)
    result = plan(cards, owned, offer, prices, priced=not args.sealed, sealed=args.sealed)
    if offer:
        save(pending, dict(before=before, owned=owned,
                           mode="sealed" if args.sealed else "offer", **result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("sync", "pending", "abandon", "confirm-import"):
        commands.add_parser(action)
    commands.add_parser("init").add_argument("--empty", required=True, action="store_true")
    importer = commands.add_parser("import")
    importer.add_argument("source", type=Path)
    importer.add_argument("--curiosa", action="store_true")
    importer.add_argument("--columns", nargs=2, metavar=("NAME", "COUNT"))
    importer.add_argument("--include", action="append", default=[], metavar="FIELD=VALUE")
    batch = commands.add_parser("plan")
    batch.add_argument("offer", type=Path)
    batch.add_argument("--sealed", action="store_true")
    purchase = commands.add_parser("apply")
    purchase.add_argument("--preview", action="store_true")
    purchase.add_argument("--exclude", action="append", default=[])
    missing = commands.add_parser("missing")
    missing.add_argument("--set", choices=SETS)
    missing.add_argument("--rarity", choices=TARGET)
    missing.add_argument("--cost", action="store_true")
    args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    try:
        with (DATA / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = run(args)
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

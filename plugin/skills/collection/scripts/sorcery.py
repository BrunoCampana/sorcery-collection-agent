"""Plan and record regular Sorcery card acquisitions."""
import csv
from datetime import datetime, timedelta, timezone
import difflib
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


def scan(path, cards, *, curiosa=False):
    columns = ["Card Name", "Quantity"] if curiosa else HEADER
    names = {key(n): n for n in cards}
    totals = Counter()
    excluded, unmatched = [], []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        fields = rows.fieldnames or []
        expected = CURIOSA if curiosa else HEADER
        if fields != expected:
            raise ValueError(f"Check CSV headers: {fields}, expected {expected}")
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f"Malformed row {rows.line_num}")
            raw = row[columns[0]].strip()
            if key(raw) in TOKENS:
                continue
            count = row[columns[1]].strip()
            if not count.isdecimal() or int(count) < 1:
                raise ValueError(f"Invalid quantity on row {rows.line_num}")
            item = dict(row=rows.line_num, name=raw, quantity=int(count))
            if curiosa and key(row["Finish"]) != "standard":
                excluded.append(dict(item, reason="Finish", value=row["Finish"]))
            elif curiosa and key(row["Set Name"]) not in {key(s) for s in SETS}:
                excluded.append(dict(item, reason="Set Name", value=row["Set Name"]))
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


def write_snapshot(inventory, totals, cards):
    """Stage and verify a new CSV in the isolated workspace."""
    if inventory.exists():
        raise FileExistsError(inventory)
    if any(n not in cards or key(n) in TOKENS or type(q) is not int or q < 1
           for n, q in totals.items()):
        raise ValueError("Invalid planned inventory. Review a fresh plan.")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(HEADER)
    writer.writerows(sorted(totals.items()))
    atomic(inventory, output.getvalue().encode())
    if counts(inventory, cards) != totals:
        raise ValueError("Verification failed. Reconcile inventory and backup before retrying.")


def select_copies(plan, totals, excluded, sealed):
    excluded = {key(n) for n in excluded}
    if excluded - {key(r["name"]) for r in plan["rows"] if r["take"] != 0}:
        raise ValueError("Unknown exclusion")
    rows = [r for r in plan["rows"] if key(r["name"]) not in excluded]
    if any(r["take"] is None for r in rows):
        raise ValueError("Resolve flagged quotes or exclude unresolved cards")
    for row in rows:
        if (type(row["take"]) is not int or row["take"] < 0
                or row["take"] > row["offered"]
                or row["take"] > max(0, row["target"] - totals.get(row["name"], 0))):
            raise ValueError("Invalid planned quantity")
    kept = [r for r in rows if r["take"]]
    return report(kept, priced=not sealed)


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

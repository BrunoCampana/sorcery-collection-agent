"""Plan and record Sorcery card acquisitions."""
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


DATA = Path("data")
CATALOG = Path(__file__).resolve().parent.parent / "data" / "catalog.json"
SETS = ["Beta", "Arthurian Legends", "Dragonlord", "Gothic", "Frost Mage Vs. Lavamancer", "Promo", "Alpha"]
TARGET = {"Unique": 1, "Elite": 2, "Exceptional": 3, "Ordinary": 4, "Avatar": 1}
TOKENS = {"lance", "skeleton", "footsoldier", "foot soldier"}
CURIOSA = ["Card Name", "Card Slug", "Quantity", "Set Name", "Printed At",
           "Product", "Finish", "Notes"]
HEADER = ["card_name", "quantity"]
DETAILS = ["set", "finish", "product", "printing_id", "printed_at", "notes"]
CURIOSA_DETAILS = ["Set Name", "Finish", "Product", None, "Printed At", "Notes"]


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


def load_catalog():
    data = read(CATALOG)
    if data["metadata"]["schemaVersion"] != 1:
        raise ValueError("Unsupported catalog schema")
    TOKENS.update(key(c["name"]) for c in data["cards"].values() if c["category"] == "Token")
    return data


class CardIndex(dict):
    """Canonical targets plus alternate names printed on individual cards."""

    def __init__(self):
        super().__init__()
        self.aliases = {}
        self.slugs = {}
        self.printings = {}
        self.tokens = set(TOKENS)


def catalog(data):
    """Select one reference edition for each playable identity."""
    result = CardIndex()
    seen = set()
    for slug, card in data["cards"].items():
        name = card["name"]
        if not name or key(name) in seen:
            raise ValueError(f"Invalid or duplicate card: {name}")
        seen.add(key(name))
        if key(name) in TOKENS or card["category"] == "Token":
            result.tokens.add(key(name))
            result.tokens.add(key(slug))
            continue
        result.slugs[key(slug)] = name
        result.printings[name] = [
            (data["sets"][p["set"]]["name"], p["finish"], p.get("product", ""), p.get("id", ""))
            for p in card["printings"]
        ]
        editions = {data["sets"][p["set"]]["name"] for p in card["printings"]
                    if p["finish"] == "Standard"}
        if not editions:
            editions = {data["sets"][p["set"]]["name"] for p in card["printings"]}
        edition = next((s for s in SETS if s in editions), None)
        rarity = "Avatar" if card["category"] == "Avatar" else card["rarity"]
        if not edition or rarity not in TARGET:
            raise ValueError(f"Review printing or rarity for {name}")
        result[name] = [edition, rarity]
        for printing in card["printings"]:
            if printing.get("printedName"):
                alias = key(printing["printedName"])
                if result.aliases.setdefault(alias, name) != name:
                    raise ValueError(f"Ambiguous printed name: {alias}")
    if seen.intersection(result.aliases):
        raise ValueError("Printed alias conflicts with a canonical name")
    if not result:
        raise ValueError("Empty catalog")
    return result


def scan(path, cards, *, curiosa=False):
    rows, excluded, unmatched = scan_inventory(path, cards, curiosa=curiosa)
    return totals_by_name(rows), excluded, unmatched


def totals_by_name(rows):
    totals = Counter()
    for (name, *_), quantity in rows.items():
        totals[name] += quantity
    return totals


def scan_inventory(path, cards, *, curiosa=False, reject_tokens=False):
    columns = ["Card Name", "Quantity"] if curiosa else HEADER
    names = {key(n): n for n in cards}
    names.update(cards.aliases)
    totals = Counter()
    excluded, unmatched = [], []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        fields = rows.fieldnames or []
        expected = CURIOSA if curiosa else HEADER
        detailed = not curiosa and fields == HEADER + DETAILS
        if fields != expected and not detailed:
            raise ValueError(f"Check CSV headers: {fields}, expected {expected}")
        detail_columns = CURIOSA_DETAILS if curiosa else DETAILS if detailed else []
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f"Malformed row {rows.line_num}")
            raw = row[columns[0]].strip()
            slug = key(row["Card Slug"]) if curiosa else ""
            tokens = cards.tokens
            if key(raw) in tokens or slug and slug in tokens:
                if reject_tokens:
                    raise ValueError(f"Tokens cannot be adjusted: {raw}")
                continue
            count = row[columns[1]].strip()
            if not count.isdecimal() or int(count) < 1:
                raise ValueError(f"Invalid quantity on row {rows.line_num}")
            item = dict(row=rows.line_num, name=raw, quantity=int(count))
            name = names.get(key(raw))
            by_slug = cards.slugs.get(slug)
            if name and by_slug and name != by_slug:
                unmatched.append(dict(item, suggestions=[name, by_slug]))
                continue
            name = name or by_slug
            if not name:
                guesses = difflib.get_close_matches(key(raw), names)
                unmatched.append(dict(item, suggestions=list(dict.fromkeys(names[g] for g in guesses))))
                continue
            details = [row[col].strip() if col else "" for col in detail_columns]
            if detail_columns:
                details[-1] = row[detail_columns[-1]]
            if curiosa and any(details[:3]):
                matches = [printing for printing in cards.printings[name]
                           if all(not value or key(value) == key(actual)
                                  for value, actual in zip(details[:3], printing))]
                if len(matches) == 1:
                    details[3] = matches[0][3]
            totals[(name, *(details if any(details) else []))] += int(count)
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


PRICE_FIELDS = ("lowPrice", "midPrice", "marketPrice", "directLowPrice", "highPrice")


def price_field(preferences, session):
    field = session.get("priceField", preferences.get("priceField", "lowPrice"))
    if field not in PRICE_FIELDS:
        raise ValueError("Unsupported TCGplayer price field")
    return field


def rarity_targets(preferences):
    overrides = preferences.get("rarityTargets", {})
    if not isinstance(overrides, dict):
        raise ValueError("rarityTargets must be an object")
    for rarity, qty in overrides.items():
        if rarity not in TARGET:
            raise ValueError(f"Unknown rarity: {rarity}")
        amount(qty, rarity)
    return TARGET | overrides


def pricing(*, priced=True):
    def optional(name):
        path = DATA / name
        return read(path) if path.exists() else {}

    preferences = optional("preferences.json")
    goals = dict(targets=preferences.get("targets", {}), rarityTargets=rarity_targets(preferences))
    if not priced:
        return goals
    session = optional("pricing-session.json")
    return dict(**goals,
                priceField=price_field(preferences, session),
                manual=session.get("manual", {}))


def price_lookup(cards, requested, prices):
    """Quote requested quantities, independent of holdings and copy targets."""
    cache = prices.get("_cache", {})
    stamp = cache.get("stamp")
    if not stamp or not timedelta(0) <= (
            datetime.now(timezone.utc) - datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z")
    ) <= timedelta(hours=48):
        cache = {}
    rows = []
    for name, quantity in requested.items():
        edition, rarity = cards[name]
        cents = cache.get("quotes", {}).get(name)
        if cents is not None:
            amount(cents, name)
        line = cents * quantity if cents else None
        rows.append(dict(name=name, edition=edition, rarity=rarity, quantity=quantity,
                         unit_cents=cents or None, line_cents=line,
                         unit_usd=money(cents or None), line_usd=money(line)))
    unpriced = [r["name"] for r in rows if r["unit_cents"] is None]
    subtotal = sum(r["line_cents"] or 0 for r in rows)
    total = None if unpriced else subtotal
    return dict(rows=rows, currency="USD", price_field=prices["priceField"],
                stamp=cache.get("stamp"), basis=cache.get("basis"),
                unpriced=unpriced, subtotal_cents=subtotal, total_cents=total,
                subtotal_usd=money(subtotal), total_usd=money(total))


def plan(cards, owned, offer, prices, *, priced=True, sealed=False):
    rows = []
    defaults = rarity_targets(prices)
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
        override = prices.get("targets", {}).get(name)
        target = defaults[rarity] if override is None else amount(override, name)
        cents = None
        from_cache = False
        source = "manual"
        if priced and have < target:
            cents = prices.get("manual", {}).get(name)
            if cents is None:
                from_cache = True
                cents = cache.get("quotes", {}).get(name)
                source = cache.get("basis", "unavailable")
            if cents is not None:
                amount(cents, name)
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
        if priced:
            line = cents * take if cents is not None and take else None
            row.update(unit_cents=cents, line_cents=line, unit_usd=money(cents),
                       line_usd=money(line), estimated=False,
                       source=source if cents is not None else None)
        if cents is not None and (cents == 0 or cents >= 100000 or (from_cache and stale)):
            row["review_quote"] = True
        rows.append(row)
    return report(rows, priced)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def write_inventory(inventory, rows, cards):
    if inventory.exists():
        raise FileExistsError(inventory)
    if any(row[0] not in cards or key(row[0]) in TOKENS or type(qty) is not int or qty < 1
           for row, qty in rows.items()):
        raise ValueError("Invalid planned inventory. Review a fresh plan.")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    detailed = any(len(row) > 1 for row in rows)
    writer.writerow(HEADER + DETAILS if detailed else HEADER)
    for (name, *details), qty in sorted(rows.items()):
        if detailed and not details:
            details = [""] * len(DETAILS)
        writer.writerow([name, qty, *details])
    atomic(inventory, output.getvalue().encode())
    actual, _, errors = scan_inventory(inventory, cards)
    if errors or actual != rows:
        raise ValueError("Verification failed. Reconcile inventory and backup before retrying.")


def select_copies(plan, totals, excluded, sealed):
    excluded = {key(n) for n in excluded}
    if excluded - {key(r["name"]) for r in plan["rows"] if r["take"] != 0}:
        raise ValueError("Unknown exclusion")
    rows = [r for r in plan["rows"] if key(r["name"]) not in excluded]
    if any(r["take"] is None for r in rows):
        raise ValueError("Resolve missing targets or exclude unresolved cards")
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

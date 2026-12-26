"""Prepare local snapshots for versioned host Library operations."""
import argparse
import csv
import json
import re
import uuid
from collections import Counter
from pathlib import Path

import sorcery as s

STATE = Path("data/session.json")
SOURCE = Path("data/current.csv")
OUTPUT = Path("data/proposed.csv")
PREFERENCES = Path("data/preferences.json")
PROPOSED_PREFERENCES = Path("data/proposed-preferences.json")
SESSION_PRICING = Path("data/pricing-session.json")


def capture(state, args, cards):
    parts = state.setdefault("parts", {})
    if args.replace != (args.part in parts):
        raise ValueError("Use a new part ID or explicitly replace an existing part")
    parts[args.part] = args.csv.read_text(encoding="utf-8-sig")
    rows = Counter()
    unknown = []
    for part, content in parts.items():
        path = Path("data/fragment.csv")
        s.atomic(path, content.encode())
        segment, _, errors = s.scan_inventory(path, cards)
        rows.update(segment)
        unknown.extend(dict(item, part=part) for item in errors)
    totals = s.totals_by_name(rows)
    state.update(offer=totals, captured_rows=encode_rows(rows), unresolved=unknown)
    state.pop("plan", None)
    return dict(copies=totals.total(), matched=totals, unresolved=unknown)


def selection(plan):
    """Only quantities and card names belong in durable purchase state."""
    return {"rows": [{k: row[k] for k in ("name", "take", "target")}
                     for row in plan["rows"]]}


def inventory(path, cards):
    rows, _, errors = s.scan_inventory(path, cards)
    if errors:
        raise ValueError(f"Review unknown names: {errors}")
    return rows


def import_preview(path, cards, current, *, curiosa):
    rows, excluded, errors = s.scan_inventory(path, cards, curiosa=curiosa)
    totals = s.totals_by_name(rows)
    owned = s.totals_by_name(current)
    result = dict(names=len(totals), copies=totals.total(), previous_copies=owned.total(),
                  excluded=excluded, unresolved=errors, added=dict(totals-owned),
                  removed=dict(owned-totals), changed=rows != current,
                  printing_details_changed=(
                      {row: qty for row, qty in rows.items() if len(row) > 1} !=
                      {row: qty for row, qty in current.items() if len(row) > 1}
                  ))
    return rows, result


def encode_rows(rows):
    return [[list(row), qty] for row, qty in sorted(rows.items())]


def decode_rows(rows):
    return Counter({tuple(row): qty for row, qty in rows})


def captured_rows(state):
    if "captured_rows" in state:
        return decode_rows(state["captured_rows"])
    return Counter({(name,): qty for name, qty in state["offer"].items()})


def confirmed_copies(state, args, cards):
    captured = captured_rows(state)
    if args.keep:
        kept = inventory(args.keep, cards)
        if kept - captured:
            raise ValueError("Confirmed copies must match the captured rows and available quantities")
        return kept

    wanted = {row["name"]: row["take"] for row in state["plan"]["rows"] if row["take"]}
    excluded = {s.key(cards.aliases.get(s.key(name), name)) for name in args.exclude}
    if excluded - {s.key(name) for name in wanted}:
        raise ValueError("Unknown exclusion")
    totals = s.totals_by_name(captured)
    kept = Counter()
    for row, available in captured.items():
        name = row[0]
        qty = 0 if s.key(name) in excluded else wanted.get(name, 0)
        if qty == totals[name]:
            kept[row] = available
        elif qty and available == totals[name]:
            kept[row] = qty
        elif qty:
            raise ValueError(f"Confirm which printing rows of {name} to keep with --keep")
    return kept


def load_prices(catalog):
    prices = s.pricing()
    quotes = Path("data/quotes.json")
    if quotes.exists():
        cached = s.read(quotes)
        if (cached.get("catalogVersion") == catalog["metadata"]["catalogVersion"]
                and cached.get("priceField") == prices["priceField"]):
            prices["_cache"] = cached
    return prices


def purchase_result(cards, owned, bought, catalog, agreed):
    settings = {} if agreed else load_prices(catalog)
    settings["targets"] = {name: owned[name] + qty for name, qty in bought.items()}
    result = s.plan(cards, owned, bought, settings, priced=not agreed)
    if agreed:
        amount, currency = agreed
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", amount) or not re.fullmatch(r"[A-Za-z]{3}", currency):
            raise ValueError("Use a nonnegative decimal amount and a three-letter currency code")
        result.update(agreed_amount=amount, agreed_currency=currency.upper())
    return result


def validate_preferences(prefs, cards):
    if not isinstance(prefs, dict) or set(prefs) - {"targets", "priceField"}:
        raise ValueError("Preferences must contain only targets and priceField")
    targets = prefs.get("targets", {})
    if not isinstance(targets, dict):
        raise ValueError("Targets must be an object keyed by canonical card name")
    for name, qty in targets.items():
        if name not in cards:
            raise ValueError(f"Unknown canonical card name: {name}")
        s.amount(qty, name)
    s.price_field(prefs, {})


def manage_preferences(args, cards):
    saved = s.read(PREFERENCES) if PREFERENCES.exists() else {}
    validate_preferences(saved, cards)
    if args.verify:
        if not PREFERENCES.exists() or saved != s.read(PROPOSED_PREFERENCES):
            raise ValueError("Saved preferences do not match the proposal")
        return dict(verified=True, saved=saved)

    session = s.read(SESSION_PRICING) if SESSION_PRICING.exists() else {}
    if args.session_price or args.reset_session_price:
        previous_field = s.price_field(saved, session)
        if args.session_price:
            session["priceField"] = args.session_price
        else:
            session.pop("priceField", None)
        if s.price_field(saved, session) != previous_field:
            session.pop("manual", None)
        s.save(SESSION_PRICING, session)
    elif args.target or args.reset_target or args.price or args.reset_price or args.reset_all:
        proposed = saved.copy()
        if args.target or args.reset_target:
            names = {s.key(name): name for name in cards}
            names.update(cards.aliases)
            raw_name = args.target[0] if args.target else args.reset_target
            name = names.get(s.key(raw_name))
            if name is None:
                raise ValueError(f"Unknown card name: {raw_name}")
            targets = proposed.get("targets", {}).copy()
            if args.target:
                targets[name] = s.amount(int(args.target[1]), name)
            else:
                targets.pop(name, None)
            if targets:
                proposed["targets"] = targets
            else:
                proposed.pop("targets", None)
        elif args.price:
            proposed["priceField"] = args.price
        elif args.reset_price:
            proposed.pop("priceField", None)
        else:
            proposed = {}
        validate_preferences(proposed, cards)
        if proposed == saved:
            return dict(changed=False, saved=saved)
        s.save(PROPOSED_PREFERENCES, proposed)
        return dict(changed=True, file=str(PROPOSED_PREFERENCES), proposed=proposed,
                    before=s.digest(PREFERENCES))

    return dict(saved=saved, default_targets=s.TARGET,
                saved_price_field=s.price_field(saved, {}),
                session_price_field=session.get("priceField"),
                effective_price_field=s.price_field(saved, session))


def run(args):
    catalog = s.load_catalog()
    cards = s.catalog(catalog)
    action = args.action
    if action == "preferences":
        return manage_preferences(args, cards)
    if action == "preview-import":
        current = inventory(SOURCE, cards) if SOURCE.exists() else Counter()
        rows, result = import_preview(args.csv, cards, current, curiosa=args.curiosa)
        if args.stage_new:
            if SOURCE.exists() or STATE.exists() or not rows or result["unresolved"]:
                raise ValueError("New inventory requires verified absence and a complete nonempty import")
            s.write_inventory(OUTPUT, rows, cards)
            result.update(file=str(OUTPUT), digest=s.digest(OUTPUT))
        return result

    current = inventory(SOURCE, cards)
    owned = s.totals_by_name(current)
    if action == "export":
        output = Path("data/sorcery-export.csv")
        s.write_inventory(output, current, cards)
        return dict(file=str(output), names=len(owned), copies=owned.total())
    if action == "inspect":
        return dict(names=len(owned), copies=owned.total(), digest=s.digest(SOURCE))
    if action == "lookup":
        return {name: owned[name] for name in s.counts(args.csv, cards)}
    if action == "missing":
        settings = load_prices(catalog) if args.cost else s.pricing(priced=False)
        return s.completion(cards, owned, settings, args.set, args.rarity, args.cost)

    state = s.read(STATE) if STATE.exists() else {}
    binding = dict(identity=args.identity, version=args.version, before=s.digest(SOURCE))
    if state and state["identity"] != args.identity:
        raise ValueError("Wrong Library file")
    if action == "resume":
        if state.get("phase") != "prepared" or any(state[k] != v for k, v in binding.items()):
            raise ValueError("Cannot resume against a different inventory")
        if "expected_rows" in state:
            s.write_inventory(OUTPUT, decode_rows(state["expected_rows"]), cards)
        else:
            s.write_snapshot(OUTPUT, Counter(state["expected"]), cards)
        return dict(transaction=state["transaction"], result=state["result"])
    if action == "verify":
        if state.get("phase") != "prepared" or state["version"] == args.version:
            raise ValueError("Expected a prepared transaction and a new version")
        matches = (decode_rows(state["expected_rows"]) == current if "expected_rows" in state
                   else state["expected"] == owned)
        if not matches:
            raise ValueError("Readback mismatch. Reconcile before retrying.")
        receipt = dict(transaction=state["transaction"], identity=args.identity,
                       version=args.version, copies=owned.total(), phase="verified")
        s.save(STATE, receipt)
        return receipt
    if action == "begin":
        if state and state["phase"] not in ("verified", "abandoned"):
            raise ValueError("An active batch already exists")
        state = dict(**binding, transaction=uuid.uuid4().hex, mode=args.mode, phase="open")
        result = state.copy()
    elif action == "abandon" and state.get("phase") == "open":
        state = dict(identity=args.identity, phase="abandoned", transaction=state["transaction"])
        result = state.copy()
    else:
        if state.get("phase") != "open" or any(state[k] != v for k, v in binding.items()):
            raise ValueError("Missing, closed or stale batch. Reconcile the Library state.")
        sealed = state["mode"] == "sealed"
        cataloging = state["mode"] == "catalog"
        importing = state["mode"] in ("import", "curiosa")
        if action == "capture" and not importing:
            result = capture(state, args, cards)
        elif action == "snapshot" and importing:
            rows, result = import_preview(args.csv, cards, current,
                                          curiosa=state["mode"] == "curiosa")
            state.update(snapshot_rows=encode_rows(rows), unresolved=result["unresolved"], plan=result)
        elif action == "plan" and not importing:
            if state.get("unresolved") or not state.get("offer"):
                raise ValueError("Resolve all captures first")
            if cataloging:
                result = dict(rows=[dict(name=name, take=qty) for name, qty in state["offer"].items()])
            else:
                prices = s.pricing(priced=False) if sealed else load_prices(catalog)
                result = s.plan(cards, owned, state["offer"], prices, sealed=sealed, priced=not sealed)
            state["plan"] = result if sealed or cataloging else selection(result)
            result = dict(result, captured_rows=encode_rows(captured_rows(state)))
        elif action == "prepare" and state.get("plan"):
            if state.get("unresolved"):
                raise ValueError("Resolve unknown names before confirming")
            if args.keep and importing:
                raise ValueError("--keep is unavailable for snapshot replacement")
            if args.agreed_amount and state["mode"] != "offer":
                raise ValueError("--agreed-amount is only for purchases")
            if importing:
                rows = (decode_rows(state["snapshot_rows"]) if "snapshot_rows" in state
                        else Counter({(n,): q for n, q in state["snapshot"].items()}))
                if args.exclude or not rows:
                    raise ValueError("Review a complete nonempty snapshot")
                totals = s.totals_by_name(rows)
                result = state["plan"]
            else:
                kept = confirmed_copies(state, args, cards)
                rows = current + kept
                totals = s.totals_by_name(rows)
                added = s.totals_by_name(kept)
                result = dict(added=dict(added), copies=kept.total())
                if state["mode"] == "offer":
                    result.update(purchase_result(cards, owned, added, catalog, args.agreed_amount))
            if rows == current:
                raise ValueError("No changes. Close with abandon.")
            s.write_inventory(OUTPUT, rows, cards)
            state.update(expected=totals, expected_rows=encode_rows(rows), phase="prepared",
                         result=selection(result) if state["mode"] == "offer" else result)
        else:
            raise ValueError("Invalid action for this batch or missing plan")
    s.save(STATE, state)
    return dict(transaction=state["transaction"], phase=state["phase"], result=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identity")
    parser.add_argument("version")
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("inspect", "export", "plan", "verify", "abandon", "resume"):
        commands.add_parser(name)
    commands.add_parser("begin").add_argument("mode", choices=["offer", "catalog", "sealed", "import", "curiosa"])
    for name in ("lookup", "snapshot", "capture"):
        command = commands.add_parser(name)
        command.add_argument("csv", type=Path)
        if name == "capture":
            command.add_argument("part")
            command.add_argument("--replace", action="store_true")
    preview = commands.add_parser("preview-import")
    preview.add_argument("csv", type=Path)
    preview.add_argument("--curiosa", action="store_true")
    preview.add_argument("--stage-new", action="store_true")
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--agreed-amount", nargs=2, metavar=("AMOUNT", "CURRENCY"))
    choice = prepare.add_mutually_exclusive_group()
    choice.add_argument("--exclude", action="append", default=[])
    choice.add_argument("--keep", type=Path)
    missing = commands.add_parser("missing")
    missing.add_argument("--cost", action="store_true")
    missing.add_argument("--set", choices=s.SETS)
    missing.add_argument("--rarity", choices=s.TARGET)
    prefs = commands.add_parser("preferences")
    edit = prefs.add_mutually_exclusive_group()
    edit.add_argument("--target", nargs=2, metavar=("NAME", "QUANTITY"))
    edit.add_argument("--reset-target", metavar="NAME")
    edit.add_argument("--price", choices=s.PRICE_FIELDS)
    edit.add_argument("--reset-price", action="store_true")
    edit.add_argument("--reset-all", action="store_true")
    edit.add_argument("--session-price", choices=s.PRICE_FIELDS)
    edit.add_argument("--reset-session-price", action="store_true")
    edit.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(run(args), ensure_ascii=False))
    except (ValueError, KeyError, OSError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

"""Prepare local snapshots for versioned host Library operations."""
import argparse
import csv
import hashlib
import json
import re
import uuid
from collections import Counter
from datetime import date, datetime, timezone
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


def inventory(path, cards, *, reject_tokens=False):
    rows, _, errors = s.scan_inventory(path, cards, reject_tokens=reject_tokens)
    if errors:
        raise ValueError(f"Review unknown names: {errors}")
    return rows


def snapshot_report(rows, current):
    totals = s.totals_by_name(rows)
    owned = s.totals_by_name(current)
    return dict(names=len(totals), copies=totals.total(), previous_copies=owned.total(),
                added=dict(totals-owned), removed=dict(owned-totals), changed=rows != current,
                printing_details_changed=(
                    {row: qty for row, qty in rows.items() if len(row) > 1} !=
                    {row: qty for row, qty in current.items() if len(row) > 1}
                ))


def import_preview(path, cards, current, *, curiosa):
    rows, excluded, errors = s.scan_inventory(path, cards, curiosa=curiosa)
    result = snapshot_report(rows, current)
    result.update(excluded=excluded, unresolved=errors)
    return rows, result


def encode_rows(rows):
    return [[list(row), qty] for row, qty in sorted(rows.items())]


def decode_rows(rows):
    return Counter({tuple(row): qty for row, qty in rows})


def adjustment_digest(rows, binding):
    """Bind a reviewed snapshot to the original inventory identity and contents."""
    content = json.dumps(dict(binding=binding, rows=encode_rows(rows)),
                         sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(content.encode()).hexdigest()


def adjustment_preview(args, cards, current, binding):
    removed = inventory(args.remove, cards, reject_tokens=True) if args.remove else Counter()
    added = inventory(args.add, cards, reject_tokens=True) if args.add else Counter()
    if not removed and not added:
        raise ValueError("Supply at least one copy to remove or add")
    unavailable = removed - current
    if unavailable:
        raise ValueError(f"Removal must match existing printing rows and quantities: {encode_rows(unavailable)}")
    rows = current - removed + added
    result = snapshot_report(rows, current)
    actual_removed, actual_added = current - rows, rows - current
    affected = set(s.totals_by_name(actual_removed)) | set(s.totals_by_name(actual_added))
    before, after = s.totals_by_name(current), s.totals_by_name(rows)
    result.update(removed_rows=encode_rows(actual_removed), added_rows=encode_rows(actual_added),
                  quantities={name: dict(before=before[name], after=after[name])
                              for name in sorted(affected)},
                  preview_digest=adjustment_digest(rows, binding))
    return rows, result


def captured_rows(state):
    return decode_rows(state["captured_rows"])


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
    if not isinstance(prefs, dict) or set(prefs) - {"targets", "rarityTargets", "priceField"}:
        raise ValueError("Preferences must contain only targets, rarityTargets and priceField")
    s.rarity_targets(prefs)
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
    elif (args.target or args.reset_target or args.rarity_target or args.reset_rarity_target
          or args.price or args.reset_price or args.reset_all):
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
        elif args.rarity_target or args.reset_rarity_target:
            overrides = proposed.get("rarityTargets", {}).copy()
            seen = set()
            for rarity, qty in args.rarity_target or []:
                if rarity in seen:
                    raise ValueError(f"Duplicate rarity: {rarity}")
                seen.add(rarity)
                overrides[rarity] = s.amount(int(qty), rarity)
            for rarity in args.reset_rarity_target or []:
                overrides.pop(rarity, None)
            if overrides:
                proposed["rarityTargets"] = overrides
            else:
                proposed.pop("rarityTargets", None)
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
                effective_rarity_targets=s.rarity_targets(saved),
                saved_price_field=s.price_field(saved, {}),
                session_price_field=session.get("priceField"),
                effective_price_field=s.price_field(saved, session))


def run(args):
    catalog = s.load_catalog()
    cards = s.catalog(catalog)
    action = args.action
    if action == "preferences":
        return manage_preferences(args, cards)
    if action == "prices":
        requested = s.counts(args.csv, cards)
        if not requested:
            raise ValueError("Supply at least one eligible card")
        if args.sets_only:
            editions = {cards[name][0] for name in requested}
            return dict(sets=[edition for edition in s.SETS if edition in editions],
                        requested=requested)
        return s.price_lookup(cards, requested, load_prices(catalog))
    if action == "preview-import":
        current = inventory(SOURCE, cards) if SOURCE.exists() else Counter()
        rows, result = import_preview(args.csv, cards, current, curiosa=args.curiosa)
        if args.stage_new:
            if SOURCE.exists() or STATE.exists() or not rows or result["unresolved"]:
                raise ValueError("New inventory requires verified absence and a complete nonempty import")
            s.write_inventory(OUTPUT, rows, cards)
            result.update(file=str(OUTPUT), digest=s.digest(OUTPUT))
        return result

    current = inventory(SOURCE, cards, reject_tokens=action in ("preview-adjust", "adjust"))
    owned = s.totals_by_name(current)
    if action == "preview-adjust":
        binding = dict(identity=args.identity, version=args.version, before=s.digest(SOURCE))
        return adjustment_preview(args, cards, current, binding)[1]
    if action == "export":
        exported_on = args.date or datetime.now(timezone.utc).date()
        output = Path(f"data/sorcery-collection-{exported_on.isoformat()}.csv")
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
        s.write_inventory(OUTPUT, decode_rows(state["expected_rows"]), cards)
        return dict(transaction=state["transaction"], result=state["result"])
    if action == "verify":
        if state.get("phase") != "prepared" or state["version"] == args.version:
            raise ValueError("Expected a prepared transaction and a new version")
        if decode_rows(state["expected_rows"]) != current:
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
        adjusting = state["mode"] == "adjust"
        if action == "capture" and not (importing or adjusting):
            result = capture(state, args, cards)
        elif action == "snapshot" and importing:
            rows, result = import_preview(args.csv, cards, current,
                                          curiosa=state["mode"] == "curiosa")
            state.update(snapshot_rows=encode_rows(rows), unresolved=result["unresolved"], plan=result)
        elif action == "adjust" and adjusting:
            rows, result = adjustment_preview(args, cards, current, binding)
            if result["preview_digest"] != args.preview_digest:
                raise ValueError("Adjustment changed since preview. Review a new preview.")
            if not result["changed"]:
                raise ValueError("No changes. Close with abandon.")
            state.update(snapshot_rows=encode_rows(rows), plan=result)
        elif action == "plan" and not (importing or adjusting):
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
            if args.keep and (importing or adjusting):
                raise ValueError("--keep is unavailable for snapshot replacement")
            if args.agreed_amount and state["mode"] != "offer":
                raise ValueError("--agreed-amount is only for purchases")
            if importing or adjusting:
                rows = decode_rows(state["snapshot_rows"])
                if args.exclude:
                    raise ValueError("Review a new snapshot instead of using --exclude")
                if importing and not rows:
                    raise ValueError("Review a complete nonempty snapshot")
                result = state["plan"]
                if adjusting and adjustment_digest(rows, binding) != result["preview_digest"]:
                    raise ValueError("Adjustment does not match the approved preview")
            else:
                kept = confirmed_copies(state, args, cards)
                rows = current + kept
                added = s.totals_by_name(kept)
                result = dict(added=dict(added), copies=kept.total())
                if state["mode"] == "offer":
                    result.update(purchase_result(cards, owned, added, catalog, args.agreed_amount))
            if rows == current:
                raise ValueError("No changes. Close with abandon.")
            s.write_inventory(OUTPUT, rows, cards)
            state.update(expected_rows=encode_rows(rows), phase="prepared",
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
    for name in ("inspect", "plan", "verify", "abandon", "resume"):
        commands.add_parser(name)
    commands.add_parser("export").add_argument(
        "--date", type=date.fromisoformat, metavar="YYYY-MM-DD",
        help="collector's local date (default: current UTC date)")
    commands.add_parser("begin").add_argument(
        "mode", choices=["offer", "catalog", "sealed", "import", "curiosa", "adjust"])
    for name in ("lookup", "snapshot", "capture"):
        command = commands.add_parser(name)
        command.add_argument("csv", type=Path)
        if name == "capture":
            command.add_argument("part")
            command.add_argument("--replace", action="store_true")
    prices = commands.add_parser("prices")
    prices.add_argument("csv", type=Path)
    prices.add_argument("--sets-only", action="store_true")
    preview = commands.add_parser("preview-import")
    preview.add_argument("csv", type=Path)
    preview.add_argument("--curiosa", action="store_true")
    preview.add_argument("--stage-new", action="store_true")
    for name in ("preview-adjust", "adjust"):
        command = commands.add_parser(name)
        command.add_argument("--remove", type=Path, metavar="CSV")
        command.add_argument("--add", type=Path, metavar="CSV")
        if name == "adjust":
            command.add_argument("--preview-digest", required=True)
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
    edit.add_argument("--rarity-target", nargs=2, action="append", metavar=("RARITY", "QUANTITY"))
    edit.add_argument("--reset-rarity-target", action="append", choices=s.TARGET)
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

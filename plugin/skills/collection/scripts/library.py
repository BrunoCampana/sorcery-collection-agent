"""Prepare local snapshots for versioned host Library operations."""
import argparse
import json
import uuid
from collections import Counter
from pathlib import Path

import sorcery as s

STATE = Path("data/session.json")
SOURCE = Path("data/current.csv")
OUTPUT = Path("data/proposed.csv")


def capture(state, args, cards):
    parts = state.setdefault("parts", {})
    if args.replace != (args.part in parts):
        raise ValueError("Use a new part ID or explicitly replace an existing part")
    parts[args.part] = args.csv.read_text(encoding="utf-8-sig")
    totals = Counter()
    unknown = []
    for part, content in parts.items():
        path = Path("data/fragment.csv")
        s.atomic(path, content.encode())
        counts, _, errors = s.scan(path, cards)
        totals.update(counts)
        unknown.extend(dict(item, part=part) for item in errors)
    state.update(offer=totals, unresolved=unknown)
    state.pop("plan", None)
    return dict(copies=totals.total(), matched=totals, unresolved=unknown)


def run(args):
    s.TOKENS.update(s.read(Path("data/tokens.json")))
    cards = s.read(Path("data/catalog.json"))
    owned = s.counts(SOURCE, cards)
    config = Path("data/prices.json")
    prices = s.read(config) if config.exists() else {}
    quotes = Path("data/quotes.json")
    if quotes.exists():
        prices["_cache"] = s.read(quotes)
    action = args.action
    if action == "export":
        output = Path("data/sorcery-export.csv")
        s.replace_inventory(output, None, owned, cards)
        return dict(file=str(output), names=len(owned), copies=owned.total())
    if action == "inspect":
        return dict(names=len(owned), copies=owned.total(), digest=s.digest(SOURCE))
    if action == "lookup":
        return {name: owned[name] for name in s.counts(args.csv, cards)}
    if action == "missing":
        return s.completion(cards, owned, prices, args.set, args.rarity, args.cost)

    state = s.read(STATE) if STATE.exists() else {}
    binding = dict(identity=args.identity, version=args.version, before=s.digest(SOURCE))
    if state and state["identity"] != args.identity:
        raise ValueError("Wrong Library file")
    if action == "resume":
        if state.get("phase") != "prepared" or any(state[k] != v for k, v in binding.items()):
            raise ValueError("Cannot resume against a different inventory")
        s.replace_inventory(OUTPUT, None, Counter(state["expected"]), cards)
        return dict(transaction=state["transaction"], result=state["result"])
    if action == "verify":
        if state.get("phase") != "prepared" or state["version"] == args.version:
            raise ValueError("Expected a prepared transaction and a new version")
        if state["expected"] != owned:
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
        importing = state["mode"] in ("import", "curiosa")
        if action == "capture" and not importing:
            result = capture(state, args, cards)
        elif action == "snapshot" and importing:
            native = state["mode"] == "curiosa"
            skipped = Counter()
            totals, excluded, errors = s.scan(args.csv, cards,
                ["Card Name", "Quantity"] if native else s.HEADER,
                curiosa=native, skipped=skipped)
            result = dict(copies=totals.total(), excluded=excluded, unresolved=errors,
                          added=dict(totals-owned), removed=dict(owned-totals))
            state.update(snapshot=totals, unresolved=errors, plan=result)
        elif action == "plan" and not importing:
            if state.get("unresolved") or not state.get("offer"):
                raise ValueError("Resolve all captures first")
            result = s.plan(cards, owned, state["offer"], prices, sealed=sealed, priced=not sealed)
            state["plan"] = result
        elif action == "prepare" and state.get("plan"):
            if state.get("unresolved"):
                raise ValueError("Resolve unknown names before confirming")
            if importing:
                if args.exclude or not state["snapshot"]:
                    raise ValueError("Review a complete nonempty snapshot")
                totals = Counter(state["snapshot"])
                result = state["plan"]
            else:
                batch = Path("data/selection.json")
                s.save(batch, dict(before=state["before"], mode=state["mode"],
                                   owned=owned, **state["plan"]))
                result = s.apply(SOURCE, batch, args.exclude, cards, preview=True)
                totals = owned.copy()
                totals.update({r["name"]: r["take"] for r in result["rows"]})
            if totals == owned:
                raise ValueError("No changes. Close with abandon.")
            s.replace_inventory(OUTPUT, None, totals, cards)
            state.update(expected=totals, phase="prepared", result=result)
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
    commands.add_parser("begin").add_argument("mode", choices=["offer", "sealed", "import", "curiosa"])
    for name in ("lookup", "snapshot", "capture"):
        command = commands.add_parser(name)
        command.add_argument("csv", type=Path)
        if name == "capture":
            command.add_argument("part")
            command.add_argument("--replace", action="store_true")
    commands.add_parser("prepare").add_argument("--exclude", action="append", default=[])
    missing = commands.add_parser("missing")
    missing.add_argument("--cost", action="store_true")
    missing.add_argument("--set", choices=s.SETS)
    missing.add_argument("--rarity", choices=s.TARGET)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args), ensure_ascii=False))
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

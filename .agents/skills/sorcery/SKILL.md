---
name: sorcery
description: Compare Sorcery offers or booster photos with a private CSV inventory, review imports, register confirmed copies and report collection gaps.
---
Read WORKFLOW.md. Run python3 sorcery.py from the project root. Reply in
the user's language. Keep private inputs under data/ and never publish them.
Sync a missing catalog. Never create an inventory without an explicit choice.
Inspect real export headers and finish values before mapping a snapshot.
Show import differences, exclusions and unknowns before confirm-import.
Never imply that Curiosa changed.

Check pending.json before starting a lot. Resume with pending. Never abandon
without explicit instruction. For regular cards count every physical copy
across photos, including repeats. Ignore every token, even if it has a rarity.
Repeated video frames do not prove extra copies. Request clarification for
uncertain names, never silently correct them. Write a fresh two-column
CSV in data/ and run plan, adding --sealed for pulls.

Show quantities, estimated versus observed USD units and lines, subtotal,
unpriced items, unresolved targets and review flags. Only flag individual
Exceptionals on request. For pulls show binder and boxes under keep and
surplus under resell. Confirm kept copies without asking about payment.
For purchases wait for confirmation. Use apply --preview with repeated
--exclude for omissions and report the revised total. Apply exactly the
confirmed selection once. Check data/collection.csv. On failure reconcile
the backup, pending state and inventory before any retry.

Use missing with optional set and rarity filters. Add --cost only on request.
Summarize large results locally. Never present an incomplete subtotal as total.

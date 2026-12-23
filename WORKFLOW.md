# Local workflow

Run from the repository root. The commands below follow `python3 sorcery.py`
unless shown in full. Only data/collection.csv is authoritative. Nothing
writes to Curiosa. Keep all inputs, photos and backups under ignored data/.

## Setup and imports

Run `sync` for the official catalog and again for new sets. A failed refresh
keeps the previous file. Beta wins reprints, followed by Arthurian Legends,
Dragonlord, Gothic and Frost Mage Vs. Lavamancer. Alpha-only and promo-only
cards are out of scope. Use regular cards only. Ignore all official Token entries,
including those with a rarity. Recognize both Foot Soldier and Footsoldier.

Choose `init --empty` only to start from scratch. Otherwise use
`import data/start.csv` with UTF-8 card_name,quantity (BOM optional).
Quote names containing commas. Positive counts for repeated names add up.

For a Curiosa snapshot use `import data/export.csv --curiosa`. The preset
checks the eight export headers, reads Card Name and Quantity, combines
reprints, and accepts Standard finish from eligible sets. Review excluded
finish and set values, ignored token totals and unresolved names against
source_copies. Preserve the original export. Confirm only after approval.

For other snapshots inspect headers, quantity semantics, variants and finish
values first. A synthetic example is
`import data/export.csv --columns Name Count --include Finish=Regular`.
Repeat --include for additional exact case-insensitive conditions. All
included rows must represent eligible regular cards. Without filters the
import assumes every row is regular. Resolve unknowns in a working copy.
Check accepted copies, excluded rows, unmatched names, additions and removals
against the original. Empty and unmatched previews cannot be confirmed.
Use `confirm-import` only after approval. This replaces counts with the
reviewed snapshot, including removals. The source stays unchanged.

## Lots and reports

- Use `plan data/offer.csv` with the same two-column format. Count each
  physical copy across all images. Suggestions require human verification.
- Use `plan data/pulls.csv --sealed` for sealed products. The first missing
  copy goes to the binder, the rest of the keep allocation to boxes.
  Resell surplus directly. Only confirmed keeps enter the collection.
- Inspect the frozen batch with `pending`. Use `abandon` to discard it
  explicitly before correcting input or updating quotes and replanning.
- Check `apply --preview --exclude Avalon`. Repeat --exclude for each
  omission. After confirmation use the same command without --preview.
  Never apply an unresolved target. Exclude it or resolve and replan.
- Use `missing` independently, optionally with `--set Beta --rarity Elite`
  and/or `--cost`. Reports group positive gaps by edition and rarity.

Commands serialize on Linux. Avoid external edits during operations. Before
replacement the existing inventory is copied to collection-<sha256>.bak.
Writes use atomic replacement and read-back checks. On failure stop and
compare pending.before, the matching backup and current quantities with
the confirmed deltas. If already applied, abandon the leftover batch.
If inconsistent, preserve the failed file, recover verified counts from the
backup and reconcile any intervening edits before making a fresh plan.

## Prices and targets

Avatar and Unique target one, Elite two, Exceptional four and Ordinary five.
A flagged Exceptional above 200 cents targets three. A missing flagged Low
leaves the decision unresolved unless already complete or overridden.
Targets never remove copies. Optional data/prices.json example (fictional
integer USD cents, never installed automatically):

```json
{"flagged":["Fireball"],"low":{"Fireball":201},"targets":{"Avalon":1},
 "averages":{"Beta":{"Ordinary":10}}}
```

Use canonical names. Migrate explicitly requested Exceptional names from
legacy low into flagged as well. Cached Low alone never flags an Exceptional.
Manual entries win. Unpriced lines leave total null. Review zero, quotes
at or above $1,000 and cached quotes older than 48 hours before acting.

Optionally run `python3 sync_prices.py` separately once daily and after
flagging a new Exceptional. It checks the TCGCSV build timestamp and reuses
local bulk snapshots. Plans and reports work offline. Only exact, unambiguous
Normal Low matches from the preferred group qualify. No market fallback.
Ordinary and unflagged Exceptional estimates use the arithmetic mean of
matched positive regular Low values per preferred set and rarity, rounded
to cents. See data/quotes.json for timestamp and sample sizes. Keep third-party
data local. Review [usage guidelines](https://tcgcsv.com/docs) and
[rights information](https://tcgcsv.com/faq) before considering distribution.

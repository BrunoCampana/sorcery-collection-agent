# Business flows

This document describes the twelve collector-facing flows reviewed during the
second business-rules and conversational UX review of Sorcery Collection Agent
(0.3.0 development snapshot, December 2026). It follows the interaction in
chronological order, pairing the end-user experience with the underlying
implementation at each step. All example inventories and prices are illustrative,
not personal data or live quotations.

Use this document alongside the [developer guide](../DEVELOPERS.md), the
[architecture review](architecture-review.md), and the executable
[collection skill](../plugin/skills/collection/SKILL.md). This is an explanation
and review of the implementation, not a replacement for the skill. Suggestions
and gaps are explicitly identified; they are not instructions to implement them.

## Flow index

| Group | ID | Flow |
| --- | --- | --- |
| A — Setup and inventory management | 01 | [Onboarding](#flow-01--onboarding) |
| A | 02 | [Import inventory](#flow-02--import-inventory) |
| A | 03 | [Export inventory](#flow-03--export-inventory) |
| A | 04 | [Manage personal preferences](#flow-04--manage-personal-preferences) |
| B — Cataloging | 05 | [Catalog owned cards](#flow-05--catalog-owned-cards) |
| B | 06 | [Catalog sealed product pulls](#flow-06--catalog-sealed-product-pulls) |
| B | 07 | [Correct or remove cards](#flow-07--correct-or-remove-cards) |
| C — Purchases | 08 | [Look up single card prices](#flow-08--look-up-single-card-prices) |
| C | 09 | [Evaluate an offer](#flow-09--evaluate-an-offer) |
| C | 10 | [Confirm and catalog a purchase](#flow-10--confirm-and-catalog-a-purchase) |
| D — Queries and reports | 11 | [Query inventory](#flow-11--query-inventory) |
| D | 12 | [Find missing cards and estimate completion cost](#flow-12--find-missing-cards-and-estimate-completion-cost) |

## Shared conventions

### Conversation and responsibilities

The skill supplies concise English phrasing, translated naturally by the host.
ChatGPT handles language, tone, photos, dictation, user decisions and authorized
Library operations. Python validates input, applies business rules and stages
results; it does not call the Library API. The host must check command outputs,
remote receipts, permissions and version checks. It must not invent inventory
contents or success receipts. Do not ask again for information already supplied.
Explicit confirmation is required before recording inventory changes; a clear
request to start an empty collection authorizes its creation, not recording
unconfirmed cards.

The commands below run with the installed skill's scripts available relative to
a temporary workspace. For brevity, `library.py ID VERSION` means
`python3 scripts/library.py ID VERSION`, with actual observed inventory identity
and version. Only commands that do not require an inventory may use placeholders.
The catalog is bundled with the skill and resolved by the Python scripts.

### Data categories and card identity

| Category | Data |
| --- | --- |
| Hard data | Bundled `data/catalog.json`, scripts and skill instructions; updated with plugin releases. |
| Persistent user data | Private Library `inventory.csv` and optional `preferences.json` per profile. |
| Persistent internal data | `internal/state.json` and `internal/backups/<transaction>.bak` in the same Library profile. |
| Ephemeral session data | Isolated working `data/` directory, including `current.csv`, `session.json`, copies of preferences, capture/query files, staged output, quote snapshots and temporary pricing settings. |
| External data | TCGCSV daily TCGplayer product/price snapshots for monetary tasks only; official Sorcery API is a maintainer-time catalog source, not a runtime dependency. |
| User input | Text, photos, voice, uploads, decisions and confirmations. |

The private Library root folder is `sorcery-collection-agent`. The default profile
uses that folder directly; additional profiles use `profiles/<slug>/`. Discovery
matches names and parent IDs exactly. No legacy names or legacy internal formats
are required for this first implementation. Curiosa import is a supported external
format, not a legacy format. Unknown printing details remain blank.

The minimal CSV header is `card_name,quantity`. The extended header is:

```csv
card_name,quantity,set,finish,product,printing_id,printed_at,notes
```

Names are resolved case-insensitively to canonical card identities, including
supported printed aliases (e.g. Apurrentice Wizard counts as Apprentice Wizard).
Quantities are positive integers. Tokens are ignored, while Avatar is a target
class. All owned editions and finishes contribute to the same per-name target;
printing rows remain separately recorded when known. Default targets are:

| Rarity | Target |
| --- | ---: |
| Avatar | 1 |
| Unique | 1 |
| Elite | 2 |
| Exceptional | 3 |
| Ordinary | 4 |

Card targets override profile rarity targets, which override defaults. Zero means the identity is not a
collection goal. They do not constrain what the collector may actually own.
Reference editions prefer Standard printings in this order: Beta, Arthurian
Legends, Dragonlord, Gothic, Frost Mage Vs. Lavamancer, Promo, Alpha. If no
Standard printing exists, use the same order among available finishes. Include
exclusive identities, including the four Dust Courts. A reference edition is
never evidence of the actual owned printing.

### Shared write protocol

One batch can be active per profile. The host discovers the authoritative CSV and
state, and Python binds a transaction to its inventory ID, version and content
hash. `begin` opens the transaction, `capture`/`snapshot`/`adjust` records the
work, and `plan` or an already reviewed snapshot determines the proposed change.
After explicit confirmation:

1. Re-read the current inventory and state. Run `prepare` in a fresh workspace;
   it writes `data/proposed.csv`, validates the result and stages the expected
   rows in a `prepared` state. Persist that state and verify its identity.
2. Back up the exact original CSV to `internal/backups/<transaction>.bak` and
   verify it. Recheck the original CSV and state before replacing the same
   inventory ID with its expected version.
3. Re-read the resulting CSV and prepared state, then run `verify` with the new
   version. It compares every expected printing row and quantity; persist the
   verified receipt before reporting success.
4. On uncertain writes, verify first. If original ID, version and digest still
   match and failure is established, explicitly confirm retry and run `resume`
   to regenerate the identical prepared output. Never replay an addition or
   abandon a prepared transaction. Stop on unexpected changes.

Initial file creation is different: verify exact name absence, create once,
check that the ID is unique in the intended parent and read back the full content.
Retry reads rather than blind creates after uncertain outcomes. This mitigates
visible duplicates; it does not guarantee atomic uniqueness in concurrent setup.

### Shared pricing policy

`sync_prices.py` fetches the daily TCGCSV snapshot from `https://tcgcsv.com`.
It checks `/last-updated.txt` (age no more than 48 hours and not in the future),
`/tcgplayer/77/groups`, then `/tcgplayer/77/<group>/products` and `/prices` for
requested reference editions. The session caches bulk results by source timestamp.
It matches catalog product IDs where available, regular names and applicable
rarities, and selects `Normal` quotes. Ambiguous or invalid quotes remain
unpriced; no zero substitution or metric fallback. Normal USD price values are
stored as integer cents. The `quotes.json` cache is scoped to the same catalog
version, indicator and timestamp. Settings precedence is temporary
`pricing-session.json`, saved `preferences.json`, then `lowPrice`. Supported
fields: `lowPrice`, `marketPrice`, `midPrice`, `directLowPrice`, `highPrice`.

Monetary results should identify the indicator, source date and missing quotes.
Manual per-name estimates belong to the session only; standalone market lookup
ignores them. No market price, agreed amount or cost history is persisted with
inventory. On refresh failure the skill directs the host to discard temporary
quotes and report unavailable prices. Host behavior must be validated separately
from offline Python tests.

### Assessment legend

| Status | Meaning |
| --- | --- |
| Implemented | Script capability and/or prescribed workflow meets the reviewed rule. |
| Partial | Core capability exists but instructions or coverage are limited. |
| Inconsistent | Contradicts an approved rule. |
| Decision needed | A product decision or improvement is pending. |
| Future | Possible expansion beyond the MVP. |

## Flow 01 — Onboarding

### 1. Objective

Introduce the agent and establish whether the user has an inventory. For new
collectors, choose between importing an existing collection and starting empty;
for returning collectors, resume work or follow the requested task directly.

### 2. Happy path

#### Step 1 — Discover the profile

**End-user.** The collector invokes the agent. Discovery happens transparently;
they do not need to locate or upload their existing CSV.

**Developer.** `SKILL.md` instructs the host to check capabilities, resolve the
profile folder and look for the exact inventory and state files. An existing
header-only CSV counts as completed onboarding. Missing, duplicate or orphaned
state must be distinguished from a verified absence. Initial discovery is read-only.

#### Step 2 — Introduce the agent and offer a choice

**End-user.** With no inventory and no specific read-only request, the agent
introduces itself using the approved phrasing:

> I'm your personal agent for managing your Sorcery TCG collection.
>
> What can I do for you?
>
> - Catalog your cards from photos, voice or text.
> - Help you decide what to keep after opening boosters.
> - Check your collection and show what's missing from your playsets.
> - Check card prices, evaluate offers, estimate costs and record your purchases.
>
> Your inventory lives in your ChatGPT Library. By default, the goal is one
> playset per card, counting reprints together.
>
> How would you like to start?
>
> 1. Import an existing collection.
> 2. Start a collection from scratch.

**Developer.** The skill handles the conversation, accepts natural replies or
option numbers and preserves attachments already provided. Verify the bundled
catalog before creating an empty inventory. Flow 02 handles imports.

#### Step 3 — Create and verify an empty collection

**End-user.** “Start from scratch.” The agent responds after confirmation of
creation: “Your inventory is ready. Whenever you like, send a photo or tell me
the card names and quantities.”

**Developer.** Recheck verified CSV and state absence. The host creates a file
containing `card_name,quantity` and no rows using the shared creation checks.
After staging the readback as `data/current.csv`, run
`library.py ID VERSION inspect`; expected totals are zero copies and zero names.
No initial transaction or backup is necessary.

### 3. Alternative scenarios

- **Returning collector:** run `inspect`; show “You have {copies} copies across
  {names} distinct cards.” Offer cataloging, sorting pulls, correcting or removing
  cards, checking the collection or gaps, price lookup, offer evaluation and export.
- **Open batch:** ask “Would you like to pick up where you left off?” before the
  general menu. Prepared batches obey recovery rules. Specific requests take
  precedence when compatible with the existing state.
- **Explicit start by cataloging:** “Start my collection by cataloging these
  cards” authorizes empty creation; retain the supplied cards and enter Flow 05.
  Do not repeat the setup question, but obtain confirmation before adding cards.
- **Read-only request:** do not create an inventory automatically. Standalone
  pricing (Flow 08) works without one.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog and onboarding instructions, read only. |
| Persistent user data | Discover `inventory.csv`; create only with authorization. Preferences are optional. |
| Persistent internal data | Discover state; none created for an empty start. |
| Ephemeral session data | `current.csv` for verified readback; discard temporary copies. |
| External data | None. |
| User input | Setup choice, direct task, attachments and confirmation. |

### 5. Business rules

An empty but existing inventory is valid. Default goals apply unless changed.
Setup requires no purchase, no legacy migration and no redundant choice if the
collector has already specified how to start. Initial import is separate from
empty setup.

### 6. Edge cases

Do not treat an incomplete Library listing as absence; do not recreate a
previously bound missing CSV. Resolve duplicates or orphaned state. Attachments
alone are not permission to create files. On unavailable host capabilities,
explain the blocker and stop before the affected write.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Initial introduction, choice and returning menu | Implemented | Approved phrasing in the skill. |
| Explicit start by cataloging | Implemented | No redundant initial choice; card confirmation remains. |
| Lowercase Library folder and no legacy paths | Implemented | First implementation only. |
| Empty inventory readback and resume | Implemented | Python tests cover empty inspect and transaction recovery; real host behavior pending. |

## Flow 02 — Import inventory

### 1. Objective

Start with an existing collection or replace an existing snapshot using a Curiosa
export or a supported CSV. The user reviews the result before anything is saved.

### 2. Happy path

#### Step 1 — Receive the file

**End-user.** “Upload your Curiosa export or a CSV with card_name and quantity
columns.” The user can also upload a CSV exported by this plugin.

**Developer.** Stage `data/input.csv`, preserving the original upload. Accept the
minimal or extended inventory header, or Curiosa's exact header:

```csv
Card Name,Card Slug,Quantity,Set Name,Printed At,Product,Finish,Notes
```

The host discovers inventory/state without writes. `scan_inventory()` validates
structure, positive quantities and identities against the bundled catalog.

#### Step 2 — Preview and resolve uncertain names

**End-user.** “Did you mean Fireball for Firebal?” Resolve uncertain rows; known
tokens are ignored. The user can approve skipping a non-token row.

**Developer.** Run `library.py ID VERSION preview-import data/input.csv` (add
`--curiosa` for Curiosa; placeholders for a new profile). `import_preview()`
returns `names`, `copies`, `previous_copies`, added/removed counts, changed and
printing-detail flags, `excluded` and `unresolved`. It is read-only. Curiosa
names and slugs must agree when both resolve; supplied details are retained and
an exact printing ID is derived only for a unique match. Corrections are made to
a working copy and revalidated.

#### Step 3 — Review and confirm

**End-user.** “Import 8 copies across 4 distinct cards?” For an existing
collection, “This will replace your inventory. 3 copies will be added and 2
removed. Confirm replacement?” Disclose changed printing details even if total
counts are unchanged.

**Developer.** Hold the approved working CSV fixed. Identical snapshots need no
write. Unresolved or empty imports are blocked by the skill. Refresh the preview
if the inventory or input changes. Import replaces the complete snapshot, not
an incremental addition.

#### Step 4 — Save and verify

**End-user.** “Imported 8 copies across 4 distinct cards.” This is shown only
following verification.

**Developer.** For new setup, rerun `preview-import data/input.csv --stage-new`
(and `--curiosa` if applicable), verify absence and create `inventory.csv` from
`proposed.csv`. No backup or initial transaction. For an existing inventory,
run `begin import` or `begin curiosa`, followed by `snapshot data/input.csv`,
then the shared `prepare`/backup/replace/`verify` protocol. Run `inspect` on the
verified readback for counts.

### 3. Alternative scenarios

- Existing inventory: the preview explicitly shows additions and removals; never
  silently merge or replace. Use Flow 05 for incremental acquisitions.
- New inventory: only create after a successful preview and confirmation.
- Cancellation: discard temporary preview before confirmation; no inventory write.
- Unrelated active batch: do not overwrite it; reconcile or resume first.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog, CSV validation and alias/printing rules. |
| Persistent user data | Read current CSV, create or replace on confirmation; preferences unchanged. |
| Persistent internal data | Replacement uses state and backup; first import needs neither. |
| Ephemeral session data | Uploaded copy `input.csv`, current/working CSV, preview JSON, proposed CSV and session state. |
| External data | None. |
| User input | CSV, corrections, skip decisions and explicit replacement/import confirmation. |

### 5. Business rules

Import is snapshot replacement, preserves known printing rows and counts
canonical identities together. For example, replacing 2 Fireball and 1 Avalon
with 3 Fireball and 1 Tithe adds 1 Fireball and 1 Tithe, removes 1 Avalon.
Unknown printing details remain blank. Import does not require price data.

### 6. Edge cases

Unsupported headers, malformed quantities and conflicting name/slug pairs require
correction. Empty or token-only imports are not committed. The first import
cannot overwrite a file that appeared after preview. A readback mismatch stops
further writes; the original backup supports recovery for replacements.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Supported CSV/Curiosa import, validation and preview | Implemented | Tested locally. |
| Full-snapshot replacement and variant preservation | Implemented | Shared commit protocol. |
| Empty snapshot replacement | Partial | Intentionally blocked by ordinary import; Flow 07 can explicitly empty inventory. |
| First import and remote conflict handling | Implemented | Host instructions; end-to-end Library validation pending. |

## Flow 03 — Export inventory

### 1. Objective

Provide a downloadable, portable copy of the current inventory without changing
it, for backup, spreadsheet use or later re-import.

### 2. Happy path

#### Step 1 — Request and retrieve

**End-user.** “Export my inventory as a CSV file.” No choices or confirmations
are required.

**Developer.** Discover the verified profile, retrieve the latest complete CSV
as `data/current.csv` and validate it through the inventory parser.

#### Step 2 — Produce the export

**End-user.** The download has a meaningful dated filename rather than a generic
internal file name.

**Developer.** Run:

```sh
python3 scripts/library.py ID VERSION export --date 2026-12-26
```

The collector's local ISO date should be supplied when available; otherwise the
script uses the current UTC date. `write_inventory()` generates and validates
`data/sorcery-collection-2026-12-26.csv`, preserving canonical quantities and
known printing details. Return its path, number of names and copies. The export
is a normalized inventory CSV, not necessarily a byte-for-byte raw copy.

#### Step 3 — Deliver the file

**End-user.** “Here's your inventory as a CSV, with 8 copies across 3 distinct cards.”

**Developer.** The host attaches the returned file. Do not replace the Library
inventory or start a transaction. If attachments are unavailable, direct the user
to their verified Library file rather than inventing a download.

### 3. Alternative scenarios

- No inventory: “I haven't found an inventory to export yet.” Do not create one.
- Existing empty inventory: export a valid header-only file.
- Active batch: export only the currently persisted inventory, not unconfirmed cards.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog and validation rules, read only. |
| Persistent user data | Read inventory only. |
| Persistent internal data | No change. |
| Ephemeral session data | `current.csv` and dated export, delivered to the user. |
| External data | None. |
| User input | Export request; optionally date/context. |

### 5. Business rules

Preserve supported printing details, include canonical quantities, and use the
dated filename `sorcery-collection-YYYY-MM-DD.csv`. Export is read-only and needs
no market data.

### 6. Edge cases

Invalid dates are rejected. Use a fresh workspace to avoid overwriting an existing
output. If inventory cannot be read or verified, report the blocker; no fabricated
export. An exported empty collection is valid, although ordinary import currently
rejects empty snapshots.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Dated export and date validation | Implemented | Optional `--date`; UTC fallback. |
| Printing detail preservation and counts | Implemented | Validated by the writer. |
| No transaction or authoritative write | Implemented | Local output only. |
| Download delivery | Implemented | Prescribed by the skill; live attachment behavior pending. |

## Flow 04 — Manage personal preferences

### 1. Objective

Let the collector modify personal copy targets by rarity or card and the default TCGplayer
price indicator, or temporarily override the indicator for the current chat.

### 2. Happy path

#### Step 1 — Read existing preferences

**End-user.** “What price indicator am I using?” or “I want four Fireballs.”
The agent retrieves the current preferences and does not ask for style choices.

**Developer.** Discover the profile and read optional Library `preferences.json`
with observed ID/version. Stage `data/preferences.json`; discard stale staged
content if absence is verified. `library.py - - preferences` can run without
inventory. `manage_preferences()` returns the saved settings, default targets,
saved price field, session override and effective field, using `validate_preferences()`.

#### Step 2 — Establish whether the change is temporary or saved

**End-user.** “Use Market for this chat” is temporary. “Make Market my default”
is persistent. If scope is unclear, ask “Use Market in this conversation or save
it as your default?” A clear save request does not need a second scope question.

**Developer.** For a temporary indicator change:

```sh
python3 scripts/library.py - - preferences --session-price marketPrice
```

This writes only `data/pricing-session.json`; reset it with
`--reset-session-price`. Changing the effective indicator clears obsolete manual
amounts. The effective indicator is selected by `price_field()`.

#### Step 3 — Stage saved changes

**End-user.** “Make Market my default, and aim for four Fireballs.” Apply each
requested preference without affecting actual holdings.

**Developer.** Individual operations are mutually exclusive CLI flags; apply
and verify one saved change before the next. For example:

```sh
python3 scripts/library.py - - preferences --rarity-target Ordinary 5 --rarity-target Exceptional 4
python3 scripts/library.py - - preferences --target Fireball 4
python3 scripts/library.py - - preferences --price marketPrice
```

Each command validates the proposal and returns `changed`, `proposed`, output
path and prior digest when changed; `data/proposed-preferences.json` is staged,
not uploaded automatically. Supported resets include `--reset-target NAME`, `--reset-rarity-target RARITY`,
`--reset-price`, `--reset-all`. Names and supported printed aliases resolve to
canonical names. Validate nonnegative integer targets and supported fields.

#### Step 4 — Persist, verify and report

**End-user.** “Saved your Fireball target of 4.” If a conversation-only price
indicator remains active, mention it.

**Developer.** Recheck prior saved preferences ID/version/content or verified
absence. Create or replace the same file using the shared checks. Read it back,
stage as `data/preferences.json`, and run `preferences --verify` against the
proposal before reporting success. A no-op needs no write. No inventory
transaction or backup is required for this preference-only change.

### 3. Alternative scenarios

- No preferences file: defaults apply; no file is created for a read operation.
- Target zero: exclude that card from goals, not from actual holdings.
- Reset: remove an individual override or restore all saved settings; active
  temporary price overrides remain separate.
- No inventory: preferences may be managed without initializing a collection.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Default rarity targets, supported fields and canonical names. |
| Persistent user data | Read/create/update `preferences.json`; inventory unchanged. |
| Persistent internal data | No inventory transaction. |
| Ephemeral session data | Staged preferences, proposed-preferences and pricing-session JSON. |
| External data | None; changing an indicator does not need a price fetch. |
| User input | Targets, indicator, save/reset or temporary scope. |

### 5. Business rules

`{"targets":{"Fireball":4},"priceField":"marketPrice"}` is a valid saved
profile. `{"priceField":"midPrice"}` in the session overrides Market until
reset. Temporary price changes are not persistent. Price selection never changes
copy targets; targets never delete or block actual holdings.

### 6. Edge cases

Reject unknown names, negative/fractional targets and invalid fields. Reconcile
concurrent saved preferences changes rather than overwriting them. Session-only
manual price amounts must not be reused after an unrelated method switch. There
is no saved preference for sets, finish goals or general pricing
formulas. `rarityTargets` applies to current and future cards unless a card has its own target.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Saved targets and price indicator; resets | Implemented | Validated proposal and readback. |
| Temporary price indicator | Implemented | Scoped to session. |
| Retrieve saved preferences for every dependent flow | Partial | Explicit in preferences and Flow 08, not consistently prescribed elsewhere. |
| Broader collection goal or manual pricing policies | Future | Per-name and rarity targets and temporary manual values are the current scope. |

## Flow 05 — Catalog owned cards

### 1. Objective

Record cards that the collector already owns, using photos, voice or text. Unlike
an offer evaluation or sealed-product sorting, every confirmed acquired copy is
eligible for the inventory, including copies exceeding playset goals.

### 2. Happy path

#### Step 1 — Start or resume a batch

**End-user.** “Help me catalog these cards.” If the user already supplied a photo
or a list, begin processing directly.

**Developer.** Discover inventory and state; if needed follow Flow 01. Resume a
matching open batch or run `library.py ID VERSION begin catalog`. The transaction
binds identity, version and digest. No price data or target computation is needed.

#### Step 2 — Capture and identify the cards

**End-user.** Send photos, dictate names or type a list. “I counted 7 copies so
far. Send the next part or tell me you're done.” Photos should leave every name
visible, including the bottom edge of sites. The user clarifies only genuinely
uncertain identities or quantities.

**Developer.** The host interprets the input and writes a UTF-8 capture CSV:

```csv
card_name,quantity,set,finish,product,printing_id,printed_at,notes
Fireball,5,Beta,Standard,,,,
Apprentice Wizard,2,,,,,,
```

Run `library.py ID VERSION capture data/part.csv photo-1`. `capture()` stores
named segments, validates and canonicalizes rows, merges counts and reports
unresolved names with candidate suggestions. A retake uses `capture ... photo-1
--replace` with the full corrected segment, preventing double counting. Every
capture invalidates the previous plan. Persist each validated state mutation.

#### Step 3 — Review the complete batch

**End-user.** “I identified 7 copies across 2 distinct cards. Shall I record them?”
The user may confirm all or only specified copies.

**Developer.** Run `plan`. In catalog mode the result is a list of the captured
names and all captured quantities (`take`), not a target-limited selection.
Planning requires nonempty, resolved captures. Preserve the exact printing rows
alongside aggregate counts. Unknown printing details do not require routine questions.

#### Step 4 — Add and verify

**End-user.** “Record them all.” After verified persistence: “I recorded 7 copies
in your inventory.”

**Developer.** Use `prepare` for the proposed quantities; `--exclude NAME` omits
an entire identity; `--keep data/keep.csv` specifies exact confirmed printing rows
and quantities. `confirmed_copies()` requires selected rows to be a subset of
captured rows. Add the selection to current inventory, then use the shared
backup/replace/verify protocol. All confirmed owned copies are recorded.

### 3. Alternative scenarios

- Explicit start with supplied cards: create the empty inventory first as in Flow
  01, then continue the same capture without asking the setup choice again.
- Multiple images/text segments: accumulate independent segments; retakes replace
  the original segment rather than adding it again.
- Partial confirmation: omit entire names or supply exact keep rows. Clarify when
  a quantity could refer to multiple printings.
- Interrupted batch: state retains captured rows and unresolved questions for
  resumption in a new chat; cancel an open batch only on explicit instruction.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog, aliases, validation. |
| Persistent user data | Read inventory; add confirmed copies on commit. |
| Persistent internal data | State captures/plan/expected rows, backup and verified receipt. |
| Ephemeral session data | `part.csv`, `fragment.csv`, `current.csv`, `session.json`, optional `keep.csv`, `proposed.csv`. |
| External data | None. |
| User input | Photos, text, voice, retakes, clarifications and confirmation. |

### 5. Business rules

If the user owns 1 Fireball, then records 5 more, the result is 6 Fireball even
though the default Exceptional target is 3. All editions/finishes count toward
the same identity but recorded printing details remain independently preserved.
Ignore tokens. Do not price the batch unless the user initiates a separate
monetary task. Recognition uncertainty is resolved before planning.

### 6. Edge cases

Hidden or unreadable titles are not guessed. Resolve ambiguous aliases, malformed
quantities and retakes. Captured printing metadata is preserved but may be
incomplete or not fully identifiable; never infer it from the reference edition.
An unrelated active batch, changed inventory version or failed readback must be
reconciled rather than overwritten. An empty confirmed selection makes no change.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Multi-segment capture and replacement | Implemented | Deterministic row aggregation. |
| Record every owned copy and preserve variants | Implemented | No target limitation. |
| Photo and voice recognition | Partial | Host capability prescribed; real-device accuracy still to be tested. |
| Partial recording, recovery and confirmation | Implemented | Shared protocol; remote execution pending validation. |

## Flow 06 — Catalog sealed product pulls

### 1. Objective

Help a collector sort cards opened from boosters or other sealed products into
first copies for a binder, additional copies for playsets and spare copies for
resale or storage. Record the copies the collector actually decides to keep.

### 2. Happy path

#### Step 1 — Start the sorting batch

**End-user.** “I opened these boosters. Help me decide what to keep and catalog
those cards.” The user sends the pulls by photos, voice or text.

**Developer.** Discover the inventory, preferences and state. Run
`library.py ID VERSION begin sealed` or resume the matching batch. Use the same
`capture` procedure as Flow 05. The host should recover saved targets before
planning; this dependency is not uniformly explicit in the current skill.

#### Step 2 — Calculate sorting recommendations

**End-user.** After all pulls have been captured, the agent explains how many
copies to put in the binder, how many to store for playsets and how many are spare.

**Developer.** Run `plan` in sealed mode. `s.pricing(priced=False)` reads targets
without quote settings, and `s.plan(..., sealed=True, priced=False)` calculates
`take = min(offered, max(0, target - owned))`, `binder = 1` when no copy is owned
and `take > 0` (otherwise zero), `boxes = take - binder` and `resell = offered - take`.

| Card | Owned | Target | Pulls | Binder | Playset boxes | Spare |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fireball | 0 | 3 | 5 | 1 | 2 | 2 |
| Apprentice Wizard | 3 | 4 | 3 | 0 | 1 | 2 |
| Avalon | 1 | 1 | 1 | 0 | 0 | 1 |

No price request is sent. `resell` is a recommendation, not a sale or a physical
inventory action.

#### Step 3 — Confirm what to record

**End-user.** “I suggest 1 for the binder, 3 for playsets and 5 spare copies.
Which would you like to record?” The user can keep the recommendations, all
pulls or selected extras.

**Developer.** Use `prepare`, `--exclude NAME` or an exact `--keep data/keep.csv`
subset. The actual confirmed selection may exceed targets, as in Flow 05.
Capture row details remain separate; ask which copies are kept when several
printings satisfy an ambiguous partial selection.

#### Step 4 — Verify inventory

**End-user.** “I recorded 4 copies in your inventory” if the four recommended
copies were confirmed. No claim that physical cards were moved or sold.

**Developer.** Add confirmed rows and apply the shared commit protocol. Do not
record spare copies unless the user wants them included, but support keeping them.

### 3. Alternative scenarios

- No previously owned copy: first needed copy is assigned to the binder and
  remaining needed copies to boxes.
- Target already met or zero: all pulls are suggested as spares.
- User keeps extras: explicit selection overrides the sorting recommendation.
- Foils/promos amongst pulls: count by canonical identity and preserve the actual
  printing details; no dedicated variant retention rule is implemented.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog and default copy targets. |
| Persistent user data | Read inventory/preferences; add confirmed copies only. |
| Persistent internal data | Batch state, plan, backup and verification receipt. |
| Ephemeral session data | Capture segments, working inventory, session state, keep/proposed CSV. |
| External data | None for sorting. |
| User input | Pulls, corrections and keep decision. |

### 5. Business rules

Sorting is based on collection goals and ownership, not rarity value or market
price. Every first needed copy gets the binder recommendation, and additional
needed copies get playset-box recommendations. `binder`, `boxes` and `resell`
sum to the captured quantity. Placement is advisory; inventory records quantities
and optional printing details, not the physical location assigned by the sorting plan.

### 6. Edge cases

Do not confuse cataloging every acquired card with sorting for retention. The
binder rule assumes a first copy belongs there; it cannot identify physical binder
contents or optimize which variant to keep. Ambiguous printing selection requires
clarification. Unavailable market prices do not matter. Capture interruptions and
concurrent inventory changes follow the shared rules.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Binder, boxes and spare recommendation | Implemented | Quantity-based and tested. |
| User override and recording surplus | Implemented | Exact confirmed selection. |
| Saved targets | Implemented | Stage profile preferences before sorting. |
| Variant-specific retention or physical location tracking | Future | Not part of the current goal model. |

## Flow 07 — Correct or remove cards

### 1. Objective

Correct an erroneous quantity, identity or printing detail, or remove copies that
were sold, traded away or otherwise left the collection. Update the actual
inventory without treating the operation as a purchase or an import replacement.

### 2. Happy path

#### Step 1 — Establish the intended change

**End-user.** “I sold two Fireballs. Remove them from my inventory.” Alternatively,
“I have two Fireballs, not five.” The latter is an absolute correction, not a
request to remove two.

**Developer.** Discover and validate current inventory/state with no writes.
Resolve the requested delta against `current.csv`, distinguish removal, absolute
correction and changing a goal (Flow 04), and identify exact existing printing
rows. If the request spans several variants and the selected rows are ambiguous,
ask which copies are affected. Do not remove more than owned.

#### Step 2 — Stage and preview the adjustment

**End-user.** Given five copies, “Remove 2 copies of Fireball? You would have 3.”
For a printing correction: explain the before/after details and ask for confirmation.

**Developer.** Prepare `data/remove.csv` and/or `data/add.csv` in the inventory
row format with positive quantities. A removal matches the actual stored row
including details and notes. An identity or printing correction removes the old
row and adds the corrected row together. Example of `remove.csv` for undetailed
copies:

```csv
card_name,quantity
Fireball,2
```

Run:

```sh
python3 scripts/library.py ID VERSION preview-adjust --remove data/remove.csv
```

`adjustment_preview()` rejects invalid tokens/rows, ensures removals are a subset
of ownership, calculates `current - removed + added` and returns before/after
counts, `removed_rows`, `added_rows`, `changed` and `preview_digest` tied to the
inventory ID, version, contents and resulting rows. Preview writes nothing.

#### Step 3 — Confirm and bind the approved change

**End-user.** “Yes, remove them.” If the result would be empty, the agent clearly
states that consequence before confirmation. If the preview is unchanged, no
write is needed.

**Developer.** Re-read the same inventory and state, then execute:

```sh
python3 scripts/library.py ID VERSION begin adjust
python3 scripts/library.py ID VERSION adjust --remove data/remove.csv --preview-digest DIGEST
```

Use the same confirmed add/remove files and digest. The script recomputes and
validates the digest; a changed preview requires new review and confirmation.
Persist the state mutations. `prepare` validates the digest again, then stages the
new snapshot. Both flags can be supplied for atomic identity/printing corrections.

#### Step 4 — Save and verify

**End-user.** “Removed 2 copies of Fireball. You now have 3.”

**Developer.** Follow the shared commit protocol. The adjustment can produce a
header-only inventory, not delete the file or reset preferences. No market prices
or purchase amounts are involved.

### 3. Alternative scenarios

- Absolute count: five owned, user says they have two; remove exactly three.
  If the correct count is higher, use `--add` for the difference.
- Wrong name or printing: remove the existing erroneous row and add the corrected
  row together. Keep unaffected details; only retain a printing ID that is valid
  for the corrected row. An unidentified printing stays blank.
- Remove the last copy or all copies: explicit confirmation of an empty result,
  preserve the authoritative file with zero rows.
- No inventory or unchanged preview: no creation or replacement; unrelated active
  batches do not get overwritten.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog and row validation. |
| Persistent user data | Read inventory; replace confirmed result; preferences unchanged. |
| Persistent internal data | Adjust transaction, backup and verified receipt. |
| Ephemeral session data | `current.csv`, `remove.csv`, `add.csv`, preview JSON/digest, `session.json`, `proposed.csv`. |
| External data | None. |
| User input | Removal/correction intent, quantities, printing decisions and confirmation. |

### 5. Business rules

Adjust the actual holdings, not targets. Exact removal must be possible from the
current rows. `current - removal + addition` is calculated atomically, so identity
and printing corrections do not affect unrelated copies. A removal may leave an
empty collection, unlike the ordinary import path. The confirmed preview is bound
to the original inventory and cannot silently be reused after a change.

### 6. Edge cases

Reject unavailable removals, unknown names, tokens, mismatched printing rows,
invalid counts and altered preview digests. If multiple physical printing rows
could satisfy a partial removal, clarify rather than silently choosing. Stop on
version conflict, stale snapshots or unverified writes. A no-op adjustment does
not need an inventory write.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Dedicated preview/adjust workflow | Implemented | Approved during this review. |
| Exact row removal, addition and atomic correction | Implemented | Preserves unaffected rows. |
| Digest binding and validation | Implemented | Rechecked before prepare. |
| Explicit adjustment to empty inventory | Implemented | Header-only snapshot. |
| Conditional remote writes and recovery | Implemented | Host instructions; real Library validation pending. |

## Flow 08 — Look up single card prices

### 1. Objective

Quote individual cards, arbitrary quantities or full playsets regardless of the
user's holdings, collection goals or intent to purchase. This standalone workflow
was added during the review; it does not require onboarding or inventory access.

### 2. Happy path

#### Step 1 — Identify the requested quantities

**End-user.** “How much do three Fireballs and one Avalon cost?” No questions
about current holdings or whether the collector intends to buy them.

**Developer.** Write `data/query.csv`:

```csv
card_name,quantity
Fireball,3
Avalon,1
```

Run `library.py - - prices data/query.csv --sets-only`. `counts()` resolves names,
aggregates quantities and ignores tokens; reject an empty eligible query or unknown
names. The response identifies the required reference sets and requested counts.
A full playset uses the default rarity quantity, not the personal target or missing
copies. Route missing-copy cost queries to Flow 12.

#### Step 2 — Select price basis and reference editions

**End-user.** Use the current price indicator unless the user explicitly specifies
another for this chat. No extra question about editions for an ordinary request.
Disclose the actual reference edition; if a different edition or finish is asked
for, explain that the current price lookup does not quote it.

**Developer.** Read optional saved profile preferences without any Library write,
stage them and clear a stale copy if absence is established. Resolve the effective
indicator. The catalog selects Beta for Fireball and Arthurian Legends for Avalon.
Citations of reference editions must not imply they are owned or requested variants.

#### Step 3 — Refresh quotes

**End-user.** Price retrieval is transparent.

**Developer.** Run `python3 scripts/sync_prices.py --set Beta --set "Arthurian
Legends"`. The TCGCSV endpoints include `last-updated.txt`, category 77 groups,
and products and prices for each requested group (e.g. Beta 23336 and Arthurian
Legends 23588). Match official regular product IDs and select valid Normal quotes.
Bulk data is fetched per group, not per card. The resulting cache is illustrative:

```json
{
  "quotes": {"Fireball": 25, "Avalon": 350},
  "priceField": "lowPrice",
  "stamp": "2026-12-26T12:00:00+0000",
  "basis": "TCGCSV Normal lowPrice 2026-12-26T12:00:00+0000",
  "catalogVersion": "2026.12.2"
}
```

#### Step 4 — Return prices and totals

**End-user.** “Fireball (Beta, Normal) is $0.25 per copy. The requested copies
total $4.25, using Low Price as of [source date].”

| Card | Reference edition | Quantity | Unit USD | Line USD |
| --- | --- | ---: | ---: | ---: |
| Fireball | Beta | 3 | 0.25 | 0.75 |
| Avalon | Arthurian Legends | 1 | 3.50 | 3.50 |
| **Total** | | **4** | | **4.25** |

**Developer.** Execute `library.py - - prices data/query.csv`. `load_prices()`
checks the catalog version and effective indicator; `price_lookup()` discards
missing/stale timestamps, uses actual market quotes (not manual offer amounts),
multiplies by the requested quantities and returns rows, source metadata, unpriced
names, subtotal and total. The `prices` branch is executed before inventory/state
access. No confirmation or persistent write is required.

### 3. Alternative scenarios

- Single name: default quantity 1; a short answer with edition and indicator is enough.
- Full playset: Fireball is Exceptional, so 3 copies × illustrative $0.25 = $0.75;
  ownership and personal targets do not change the price of a full playset.
- Specific Alpha, foil or alternate promo: explain limitation rather than substitute
  a Beta Normal quote. Exclusive eligible promo identities can have reference quotes.
- No inventory or open cataloging batch: independent market lookup still works.
- Partial prices: list missing names and quoted subtotal; do not claim a complete total.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog, edition order, supported indicators. |
| Persistent user data | Read optional saved preferences; no inventory required. |
| Persistent internal data | None. |
| Ephemeral session data | `query.csv`, staged preferences, pricing-session config, TCGCSV snapshots and `quotes.json`. |
| External data | Daily TCGCSV product/price data; access required to check/update snapshot. |
| User input | Names, quantities, optional indicator and variant request. |

### 5. Business rules

Quote arbitrary requested quantities independently of the number owned or target.
For example, 7 Fireball at $0.25 cost $1.75 whether the user holds 0 or 5 copies.
Use individual Normal USD quotes for reference printings, selected indicator and
source date; no fallback to another indicator or invented quote. Separate totals
from quoted subtotals. The inventory is irrelevant to this flow.

### 6. Edge cases

Unknown names require clarification. Tokens are excluded. Specific variant
pricing, stock, shipping, condition and retailer availability are outside the
current scope. When the refresh fails or cache is stale, report missing prices.
A reference quote is not a live seller offer.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Standalone `prices` command and reference set resolution | Implemented | Added during this review. |
| Arbitrary quantities, prices and totals | Implemented | Independent of holdings and copy targets. |
| No onboarding or transaction; saved indicator | Implemented | Explicit skill instructions and isolated read-only command. |
| Missing/stale price handling | Implemented | Tested with synthetic cache data. |
| Arbitrary editions, foils and variant pricing | Future | Not included in the MVP. |

## Flow 09 — Evaluate an offer

### 1. Objective

Recommend which of the offered cards are needed to meet the collector's goals and
estimate their reference cost. Offers can be selectable lots, individual priced
cards or whole-lot offers. Actual acquisition and inventory registration are a
separate confirmation in Flow 10.

### 2. Happy path

#### Step 1 — Start or resume the offer

**End-user.** “A friend offered me these cards. Which ones should I buy?” The
agent asks for photos, names or quantities only if they have not been supplied.

**Developer.** Discover verified inventory and state, recover the saved preferences
needed for recommendations
and run `library.py ID VERSION begin offer` or resume a matching open offer.
This binds the batch to the current inventory and leaves inventory unchanged.
Although evaluation does not modify inventory, the offer state is persisted to
allow cross-chat resumption.

#### Step 2 — Capture the offered copies

**End-user.** “Five Fireball, two Avalon and three Apprentice Wizard.”
“I identified 10 copies in the offer. Anything to add?”

**Developer.** Write `data/part.csv` with the counts and any provided printing
details. Execute `capture data/part.csv part-1`; repeat for additional segments,
use `--replace` for corrections, and resolve unknown names before planning.

#### Step 3 — Calculate what the collector needs

**End-user.** The agent cross-checks ownership and goals without asking the
collector to report that information again.

**Developer.** `plan()` calculates `take = min(offered, max(0, target - owned))` and
`surplus = offered - take`. The target is personalized when an override exists.
For an example inventory and offer:

| Card | Rarity | Owned | Target | Offered | Recommend | Skip |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fireball | Exceptional | 1 | 3 | 5 | 2 | 3 |
| Avalon | Unique | 1 | 1 | 2 | 0 | 2 |
| Apprentice Wizard | Ordinary | 3 | 4 | 3 | 1 | 2 |
| **Total** | | | | **10** | **3** | **7** |

This calculation and pricing occur in the same `plan` execution.

#### Step 4 — Price the recommendation

**End-user.** The agent estimates the unit and line costs of the needed cards.

**Developer.** Apply Pricing for necessary reference sets (Beta in this example)
and run:

```sh
python3 scripts/sync_prices.py --set Beta
python3 scripts/library.py ID VERSION plan
```

`load_prices()` loads the staged preferences, session settings and compatible
cache. `plan()` looks up prices only when `owned < target`, allowing explicitly
supplied manual amounts for this calculation; it reports unit/line values, source,
missing prices, subtotal and review flags (zero, at least $1,000 or stale cache).
The skill requires refresh and discard of unavailable quotes. Price never changes
`take`. A Normal reference price for another offered variant must be disclosed.

#### Step 5 — Present the recommendation

**End-user.** “I suggest buying 3 copies toward your goals. Their quoted subtotal
is $0.60.”

| Recommended card | Quantity | Unit USD | Line USD |
| --- | ---: | ---: | ---: |
| Fireball | 2 | 0.25 | 0.50 |
| Apprentice Wizard | 1 | 0.10 | 0.10 |
| **Total** | **3** | | **0.60** |

Skip three Fireball, two Avalon and two Apprentice Wizard. Include source
indicator/date and any unavailable prices. This is a recommendation, not a
completed purchase.

**Developer.** Return the full JSON plan to the host. `selection()` strips it to
names, `take` and targets before persisting the offer plan in state, keeping
monetary amounts out of persistent state. Leave the offer open for Flow 10 or
explicit abandonment.

### 3. Alternative scenarios

- **Seller states a price:** for example, $0.90 for the recommended selection is
  $0.30 (50%) higher than the illustrative $0.60 reference. The host can compare
  supplied terms, but no dedicated seller-price input or comparison is prescribed.
- **Whole-lot offer:** combine Flow 08's independent valuation of all offered
  copies with the plan for needed copies. For a fixed asking price, distinguish
  the value of the whole lot from needed-copy reference cost and count extras.
  This combination is proposed, not an explicit existing workflow.
- **Restrictions:** “Only Uniques and Elites” can be interpreted using catalog
  rarities, but `plan` has no offer-specific rarity/budget filter. Do not allow a
  conversationally filtered result to accidentally commit a different selection.
- **Unpriced cards:** retain quantities; list unavailable prices separately.
- **Interrupted or no interesting cards:** resume matching open state and refresh
  prices. If all targets are satisfied, take zero; do not record any cards unless
  actual acquisition is later confirmed.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog, default goals, pricing policy. |
| Persistent user data | Read inventory and preferences only. |
| Persistent internal data | Open offer, capture rows and nonmonetary plan. |
| Ephemeral session data | Current CSV, segments, session, temporary preference/price files and quotes. |
| External data | TCGCSV reference prices for monetary evaluation. |
| User input | Offer cards/quantities, printing details, seller terms and constraints. |

### 5. Business rules

Recommend only the missing quantity within availability. A zero target or already
complete playset yields zero recommended copies. All owned variants are counted
by identity. Prices are individual reference estimates, and do not establish the
seller's agreed price. Actual acquisition of extras is allowed in Flow 10.

### 6. Edge cases

Clarify ambiguous names and captured rows, handle missing/invalid prices, avoid
silently pricing variants as equivalent to Normal, and stop on stale inventory
bindings or unrelated active batches. An absent inventory requires a product
choice about comparison context; `begin offer` needs an existing CSV. The script
cannot optimize a budget or establish stock and shipping conditions.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Capture, ownership comparison, recommendation and pricing | Implemented | Tested locally. |
| Resume and persistence of nonmonetary selection | Implemented | Inventory unchanged while evaluating. |
| Compare seller asking price to market | Partial | Host can calculate; not explicit in skill. |
| Evaluate whole-lot asking price | Partial | Reuse Flow 08; not explicitly orchestrated. |
| Saved preferences staging and one-off restrictions | Partial | Model must ensure actual confirmed selection matches. |
| Budget optimization | Future | Outside MVP. |

Review recommendation (not implemented): add short skill instructions to compare
seller terms when given, use Flow 08 for the whole-lot reference value, and load
saved preferences before planning. No new pricing infrastructure is necessary.

## Flow 10 — Confirm and catalog a purchase

### 1. Objective

Record the copies actually acquired, whether they match the recommendation, omit
some cards, include extras or represent the entire lot. Purchase evaluation is
advisory; inventory represents reality, not the target collection.

### 2. Happy path

#### Step 1 — Confirm the actual purchase

**End-user.** Continuing Flow 09: “I bought the three recommended cards for
$0.55. Record them.” Do not repeat questions if quantities, amount and intent
are explicit. If unclear, “Confirm that you bought 3 copies?” Do not treat mere
intent to buy as completed acquisition.

**Developer.** Retrieve the open offer, current inventory and captured/selected
rows. Validate inventory identity, version and digest. Distinguish an agreed
amount from the quoted estimate.

#### Step 2 — Determine exact copies

**End-user.** The confirmed selection is two Fireball and one Apprentice Wizard.
If the collector bought a different selection, use that latest confirmation.

**Developer.** `confirmed_copies()` uses `prepare` for the recommended selection,
`--exclude NAME` for whole-name omissions, or `--keep data/keep.csv` for exact
confirmed rows. The keep CSV must be a subset of captured printing rows; existing
targets do not limit the actual selection. Clarify when partial selection across
variants is ambiguous.

#### Step 3 — Prepare the update and summary

**End-user.** The amount actually paid is included in the purchase summary if
provided. It is optional; lack of a purchase price is not a blocker.

**Developer.** Execute:

```sh
python3 scripts/library.py ID VERSION prepare --agreed-amount 0.55 USD
```

`purchase_result()` sets local target values equal to owned + bought for purposes
of calculating the purchase result, ensuring all confirmed copies are considered.
With `--agreed-amount`, validate a nonnegative decimal and three-letter currency
code, use the actual agreed amount and skip reference pricing. Without it,
calculate a reference estimate from available quotes; never label it as paid.
For example, original `Fireball,1` and `Apprentice Wizard,3` become 3 and 4.
`write_inventory()` writes and validates `data/proposed.csv`. The prepared state
contains expected rows and nonmonetary selection only.

#### Step 4 — Commit and verify

**End-user.** No further interaction unless there is a conflict or uncertainty.

**Developer.** Persist prepared state; save and verify exact original backup;
recheck and replace the authoritative CSV using its expected version; read it back
and run `verify` with the new version. Verification compares every expected row.
If outcome is uncertain, verify before retrying; `resume` recreates the exact
prepared output only against the original binding under the recovery rules.

#### Step 5 — Report the completed purchase

**End-user.** “I recorded 3 purchased copies.” Example:

| Card | Added | Now owned |
| --- | ---: | ---: |
| Fireball | 2 | 3 |
| Apprentice Wizard | 1 | 4 |

Amount paid: $0.55. Inventory updated and verified.

**Developer.** Persist the verified receipt containing transaction ID, inventory
ID, version, total copies and `phase: verified`. Do not persist a financial ledger
or purchase amount; the host uses the transient output for the current summary.

### 3. Alternative scenarios

- Partial purchase: `prepare --exclude "Apprentice Wizard"` omits that whole name;
  use exact `--keep` for partial quantities.
- Extras: if five Fireball were offered and all five bought, use `--keep` with
  five and record them even if target is three.
- Whole lot: use all captured rows and e.g. `--agreed-amount 30.50 BRL`. Preserve
  the currency supplied; conversion is not required for recording actual holdings.
- No price disclosed: record confirmed cards, treating any quote as reference only.
- Purchase without previous evaluation: Flow 05 can catalog already-owned cards;
  explicitly routing a direct completed acquisition without redundant evaluation
  is a proposed skill clarification.
- Interrupted commit: reconcile prepared state and readback; do not replay cards.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog and row validation. |
| Persistent user data | Read and replace inventory; optional preferences read. |
| Persistent internal data | Prepared state, backup, verified receipt. |
| Ephemeral session data | Current, keep, proposed and session files; monetary estimates and agreed amount in transient output only. |
| External data | TCGCSV only if market reference estimate needs refreshing; not necessary for an agreed price. |
| User input | Explicit purchase confirmation, exact copies/printings and optional agreed amount/currency. |

### 5. Business rules

Every confirmed acquisition contributes to inventory; no goal prevents recording
it. Confirmed quantities cannot exceed the captured offer unless the capture is
updated first. Preserve supplied variants. Price is optional and not persisted.
If quote-based terms were approved, the skill requires rechecking before commit
and reconfirming any changes. Already-agreed terms take precedence. Do not claim
success until complete readback verifies.

### 6. Edge cases

Reject invalid selection rows, uncertain partial printing choices, stale inventory
versions and conflicting transactions. No additions on empty selection. The user
can abandon an open unpurchased offer, not discard prepared state to retry blindly.
An interrupted session may not retain the previously stated monetary amount in
persistent state; do not invent it when reporting recovery.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Confirm recommendation, partial/excess/whole-lot purchases | Implemented | Local tests exercise exact variants and extra copies. |
| Agreed amount and currency, optional reference estimates | Implemented | Amount not persisted. |
| Backup, readback and replay prevention | Implemented | Shared protocol, remote execution validation pending. |
| Direct completed purchase without earlier evaluation | Partial | Catalog path exists; explicit transition could avoid redundant estimates. |
| Persistent purchase history/cost basis | Future | Outside the approved architecture. |

Review recommendation (not implemented): clarify in the skill that cards already
acquired and explicitly approved for recording need no offer evaluation.

## Flow 11 — Query inventory

### 1. Objective

Answer natural-language questions about the current collection without requiring
manual CSV handling. Typical inputs are total counts, whether a card is owned,
quantities of listed cards, and more specific group/variant/excess queries.
This is a read-only flow.

### 2. Happy path

#### Step 1 — Interpret the request

**End-user.** “How many Fireball, Avalon and Tithe do I have?” No further question
when names are clear and known.

**Developer.** The skill selects `inspect` for total statistics and `lookup` for
owned counts. The bundled catalog defines canonical identities and aliases.

#### Step 2 — Retrieve current inventory

**End-user.** No new upload required, even in another chat.

**Developer.** Resolve the verified profile folder and obtain the authoritative
CSV ID, version and contents. Stage `data/current.csv`. The Python parser
validates structure and counts. No transaction or persistent update.

#### Step 3 — Execute the lookup

**End-user.** The agent counts all editions/finishes of each requested identity.

**Developer.** Write:

```csv
card_name,quantity
Fireball,1
Avalon,1
Tithe,1
```

Then run `library.py ID VERSION lookup data/query.csv`. Quantity 1 is merely a
query-row convention, not a desired quantity. Aggregation is by canonical name.
For example, two Beta Standard Fireball, one Alpha Foil Fireball and one Fireball
with unknown printing produce four copies. A known but absent name returns zero.

#### Step 4 — Present results

**End-user.** “You own 4 copies of Fireball.” For a list:

| Card | Owned |
| --- | ---: |
| Fireball | 4 |
| Avalon | 1 |
| Tithe | 0 |

**Developer.** Use actual JSON (e.g. `{"Fireball":4,"Avalon":1,"Tithe":0}`).
No prices, state mutation or inventory write. Requests about gaps use Flow 12.

### 3. Alternative scenarios

- General statistics: `inspect` returns `names`, `copies` and content digest.
  Present total copies and distinct identities, not count of printing rows.
- Rarity list: the catalog has rarity/type and the CSV has ownership, but there
  is no dedicated inventory filter CLI. A local cross-reference is possible.
- Specific printing: current `lookup` aggregates by name even if edition/finish
  appears in the query. To answer accurately, distinguish stored rows and unknown
  details rather than claiming the reference edition was owned. For the example
  above: one Alpha Foil, two Beta Standard, one unknown.
- Excess: a report could calculate `max(0, owned - target)` per name. No dedicated
  excess-report command yet.
- Empty existing inventory: `inspect` gives zero. Missing inventory: state that
  none was found, without implicitly starting setup.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Catalog, identities, rarities, types and printings. |
| Persistent user data | Read inventory; preferences only for target-related questions. |
| Persistent internal data | No state or backup change. |
| Ephemeral session data | `current.csv`, `query.csv` and JSON result. |
| External data | None. |
| User input | Names, requested statistics or filters. |

### 5. Business rules

All editions/finishes count together for owned totals. A recognized absent card
has zero copies; an unknown name requires clarification. Tokens are not counted.
Unknown owned printing details cannot be inferred from the catalog. The reference
edition describes policy, not a physical copy. Do not count unconfirmed captures
in the authoritative inventory.

### 6. Edge cases

Ambiguous or invalid names require resolution. Unavailable inventory must not be
fabricated. The bundled catalog has rarity and type, but not element or mana cost,
so filtering on those attributes requires future catalog expansion. Existing
inventory metadata can be incomplete; do not promise exact variant totals when
unknown rows may affect them.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| `inspect` totals and `lookup` name-based counts | Implemented | Verified with simulated multi-printing inventory. |
| Aliases, zero counts, read-only behavior | Implemented | Tested locally. |
| Rarity, variant and excess reports | Partial | Data available with limitations; no dedicated commands. |
| Element/mana cost filters or gallery | Future | Not in the current catalog/product scope. |

Review recommendation (not implemented): explicitly distinguish recorded printing
information from catalog references when answering printing-specific questions.
The MVP does not need extensive reporting or a replacement collection-browsing UI.

## Flow 12 — Find missing cards and estimate completion cost

### 1. Objective

Identify the copies needed to reach the collector's goals and optionally estimate
how much they would cost. Queries may cover the entire goal collection, a reference
set or rarity, first missing copies or full playsets.

### 2. Happy path

#### Step 1 — Interpret the scope

**End-user.** “What am I missing to complete my Beta playsets, and how much
would it cost?” The agent identifies the set, goal and monetization request
without asking again for saved targets.

**Developer.** The `missing` command accepts optional `--set`, `--rarity` and
`--cost`. Fetching prices is not required for a quantities-only request.

#### Step 2 — Read the inventory and targets

**End-user.** The agent retrieves the collection and personal goals transparently.

**Developer.** Stage current inventory and optional preferences. Use the bundled
catalog and `s.pricing(priced=False)` for a count-only report; `load_prices()` for
costs. For example, saved `{"targets":{"Fireball":4,"Tithe":0}}` means four
Fireball and no Tithe goal, without changing their owned quantities. The skill
prescribes applying saved targets but should explicitly ensure their retrieval.

#### Step 3 — Calculate missing quantities

**End-user.** The agent reports what the collection lacks rather than recommending
copies already owned. Illustrative sample with default goals:

| Card | Rarity | Owned | Target | Missing |
| --- | --- | ---: | ---: | ---: |
| Fireball | Exceptional | 1 | 3 | 2 |
| Apprentice Wizard | Ordinary | 3 | 4 | 1 |
| Golden Harp | Elite | 0 | 2 | 2 |
| Avalon | Unique | 1 | 1 | 0 |
| Tithe | Unique | 0 | 1 | 1 |

**Developer.** Run `library.py ID VERSION missing` (or e.g. `missing --set Beta
--rarity Exceptional`). `completion()` selects canonical identities by reference
set/rarity, uses `plan()` with no offer-quantity limit and computes
`missing = max(0, target - owned)`. It excludes fully satisfied identities and
regroups the rest by edition and rarity. Reprints are not duplicated across sets.

#### Step 4 — Obtain the optional estimate

**End-user.** Costs are included only if requested.

**Developer.** Determine sets with missing copies, refresh the relevant reference
quotes with `python3 scripts/sync_prices.py --set Beta --set "Arthurian Legends"`
and run `library.py ID VERSION missing --cost`, preserving any filters. The same
quantities apply regardless of prices, and line costs multiply missing quantities
by individual per-card prices. Example with fictitious values:

| Card | Missing | Unit USD | Line USD |
| --- | ---: | ---: | ---: |
| Fireball | 2 | 0.25 | 0.50 |
| Apprentice Wizard | 1 | 0.10 | 0.10 |
| Golden Harp | 2 | 1.25 | 2.50 |
| Tithe | 1 | 15.00 | 15.00 |
| **Total** | **6** | | **18.10** |

#### Step 5 — Present the completion report

**End-user.** “You're missing 6 copies, including 2 first copies.” Present an
appropriate summary by set and rarity with optional costs and detailed list on
request. For the sample:

| Reference set | Missing copies | First copies | Cost USD |
| --- | ---: | ---: | ---: |
| Beta | 3 | 0 | 0.60 |
| Arthurian Legends | 3 | 2 | 17.50 |
| **Total** | **6** | **2** | **18.10** |

Disclose price source, indicator and date. Distinguish identities the collector
does not currently own from additional copies needed for playsets.

**Developer.** `completion()` returns grouped data with `copies` and `rows` per
set/rarity, including name, owned, target, take and optional pricing fields. Host
can count first copies by rows having `owned == 0`, and additional copies as the
remaining missing quantities. Global monetary output includes `unpriced`,
`subtotal_cents` and `total_cents` (null if incomplete). No transaction or
inventory write is needed.

### 3. Alternative scenarios

- First copies only: filter rows with `owned == 0`. If pricing just first copies,
  quote one of each such identity rather than the full missing quantity. No
  dedicated first-copy cost flag exists; use Flow 08 or compute from unit quotes.
- Several sets or rarities: the CLI accepts one set and one rarity per execution;
  make separate calls or filter local grouped output. Do not count duplicates.
- Reprints: a Fireball copy from Alpha contributes to the Beta reference target.
  Physical-set completion is a different objective from canonical goals.
- Exclusives: Erik's Curiosa (Alpha) and the four Dust Courts (Promo) enter the
  default goal universe, unless individually excluded. Do not skip all Alpha or
  all Promo by default.
- Incomplete price data: if Tithe has no quote in the sample, report quoted
  subtotal $3.10, one unpriced copy, and no complete total.
- Complete collection: empty groups, zero missing copies. Empty existing
  inventory: all nonzero targets are missing. Missing inventory is distinct.
- Sealed decks: product completeness is not playset completeness. Owning a full
  preconstructed deck does not imply meeting every target.

### 4. Data lifecycle

| Category | Use |
| --- | --- |
| Hard data | Canonical catalog, set priority, rarities and default targets. |
| Persistent user data | Read inventory and preferences only. |
| Persistent internal data | None. |
| Ephemeral session data | Current CSV, staged preferences, grouped report, optional pricing-session, quotes and bulk snapshots. |
| External data | TCGCSV only for requested monetary estimates. |
| User input | Scope, target-related intent, one-copy/playset distinction and optional price indicator. |

### 5. Business rules

Targets are per canonical identity, not per printing. A personal zero target
excludes that identity from the report. Surplus copies cannot offset another
card's missing copies. First-copy count is the number of missing identities with
zero ownership; extra copies needed within the same playset are separate. Pricing
is optional and does not change the missing quantities. Do not substitute zero for
unavailable quotes or label a partial subtotal as the complete cost.

### 6. Edge cases

Reject invalid inventory/header/quantities or reconcile missing files; do not
initialize a collection merely to answer a read-only request. Use verified
persisted inventory rather than pending captures. Price failures yield partial or
unavailable estimates. The catalog does not contain element or mana cost, so those
ordering/filtering requests are not covered by existing metadata. New cards need
a catalog release; do not silently replace the bundled catalog. References to
sets must not imply individual printing-based goals.

### 7. Current implementation assessment

| Capability | Status | Notes |
| --- | --- | --- |
| Missing quantities, personal targets and set/rarity grouping | Implemented | Deterministic and tested. |
| Exclusive identities and reprint deduplication | Implemented | Canonical catalog policy. |
| Optional price estimates and partial subtotal | Implemented | Tested with simulated prices. |
| Identify missing first-copy identities | Implemented | `owned == 0` in report; skill prescribes separation. |
| Estimate first copies only | Partial | Needs intentional quantities rather than playset subtotal. |
| Retrieve preferences before report | Implemented | Stage profile preferences before reporting. |
| Advanced filters, physical-set/variant goals | Future | Additional product decisions and data required. |

Review recommendation (not implemented): make saved preference retrieval explicit
and distinguish first-copy-only estimates from full playset completion. Existing
scripts are sufficient for the MVP.

## Review outcome

All twelve flows were reviewed. Approved changes during this business-rules
review were implemented locally: onboarding phrasing and simplified naming,
dated exports, dedicated inventory adjustments and independent single-card price
lookup. Other proposed improvements remain unimplemented unless explicitly
approved. This document records explanations and gaps rather than adding behavior.

The 0.3.0 development snapshot passed 45 offline automated tests (`python3 -m
unittest`), including extracted plugin ZIP script invocations and synthetic
catalog, inventory and price scenarios. These tests do not prove real ChatGPT
host behavior: Library discovery/creation, conditional replacements, resume,
photo/dictation capture, price refresh and download delivery still need an
end-to-end pilot in a disposable profile. The product has sufficient core scope
for that MVP validation; broader reporting, variant pricing and architecture
refactoring can follow actual usage.

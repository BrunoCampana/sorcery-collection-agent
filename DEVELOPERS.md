# Developer guide

Sorcery Collection Agent handles end-to-end collecting tasks. The pilot
ships as a skills-only ChatGPT plugin.

## Further documentation

- [Business flows](docs/business-flows.md) — the twelve collector-facing
  workflows, from the end-user and developer perspectives, including business
  rules, data lifecycles and implementation assessments.
- [Architecture review](docs/architecture-review.md) — the 0.3.0 architecture
  assessment and possible future improvements.

Keep top-level Markdown documents in uppercase (for example, `README.md` and
`DEVELOPERS.md`). Put detailed reference and review documents in `docs/` using
lowercase, hyphen-separated filenames.

## Development and release

Use Python 3.10+ with the standard library. Run from the repository root.

```sh
python3 -m unittest
python3 build_plugin.py
```

Tests run offline with synthetic inputs. Plugin tests extract a fresh ZIP
and invoke the bundled scripts in subprocesses.

Set the version in [plugin.json](plugin/plugin.json). The builder packages
an explicit allowlist of the manifest, icon, skill, bundled catalog, three scripts and MIT
license into dist/. Inspect the archive with `python3 -m zipfile -l PATH`.
Publish the tested ZIP as an asset on the matching GitHub tag. GitHub's
automatic source archives lack the assembled plugin layout. Keep all
personal data, photos, credentials and downloaded datasets out of Git.

## Troubleshooting in ChatGPT

Send `/sorcery-debug on` as a standalone message in the plugin conversation.
Then reproduce the issue or ask which checks actually ran. Use
`/sorcery-debug status` to check the mode and `/sorcery-debug off` to leave it.
Each chat starts with diagnostics off. These text controls are interpreted
by the skill and do not register native ChatGPT commands. Anyone can request
sanitized diagnostics. No extra privileges or persistent logging are involved.

Run the [conversational acceptance checks](docs/import-acceptance.md) in the
target host. The skill cannot enforce a programmatic filter on model output
or control host-rendered tool activity.

## Architecture

The [collection skill](plugin/skills/collection/SKILL.md) directs the host.
The host understands photos and language, manages permissions and transfers
files between Library and a temporary workspace. The bundled
[Library adapter](plugin/skills/collection/scripts/library.py) consumes
the observed ID, version and local CSV. It returns JSON receipts and
staged output. [sorcery.py](plugin/skills/collection/scripts/sorcery.py) implements collection rules,
validation and planning. [sync_prices.py](plugin/skills/collection/scripts/sync_prices.py)
fetches public prices on demand for the current session.

### Transaction lifecycle

For initial setup, the host checks exact filenames before and after ordinary
Library creation and verifies the returned ID, version and contents. This
detects visible duplicates but cannot guarantee atomic uniqueness across
concurrent sessions. Use a single setup session per profile. On ambiguous
creation, retry reads only. Existing files still require version checks.

1. Resolve one profile CSV and state file. Check identity and read the latest
   versions. Bind an open transaction to inventory ID, version and digest.
2. Capture named segments, preview a complete snapshot or preview exact
   inventory adjustments. Capture corrections replace a segment. Each
   mutation persists state with an expected-version check.
3. Review a deterministic plan. After confirmation, prepare a separate CSV
   and persist expected quantities before touching the authoritative CSV.
4. Back up the original, recheck state and replace the existing CSV using
   its observed version. Read the same ID again and verify all counts in a
   newer version before closing the batch.
5. On uncertain outcomes, reconcile both files. Verify an already committed
   write. Resume only after confirming failure against the same original
   version and digest. Unexpected changes require manual reconciliation.

The host enforces remote identity, conditional writes and backup persistence.
The scripts validate the supplied snapshots. State and inventory are separate
writes, so a prepared state may outlive a successful inventory replacement.

## Architecture decision records

### ADR 1 — Conversational agent

Reuse the host for language, photos, dictation and files. Users describe a
task and confirm its result. A custom gallery, deck builder, scanner and
marketplace would expand the product beyond collection management.

When adding or reviewing a workflow, include short suggested wording in
SKILL.md wherever a choice, confirmation or result benefits from consistency.
Keep examples next to the relevant step. Use English as the source for
translation and leave personal style to ChatGPT. Keep mandatory checks
separate from adaptable wording.

### ADR 2 — Single plugin source tree

Keep matching, validation, counts, prices and writes in standard-library
Python. The plugin/ directory mirrors the ZIP layout. The builder adds
the repository license and preserves script paths. The model handles
ambiguous evidence with the collector before committing changes.

### ADR 3 — One authoritative CSV per profile

ChatGPT Library provides cross-chat persistence. Inventory rows require
`card_name` and a positive integer `quantity`. The extended CSV adds
`set,finish,product,printing_id,printed_at,notes`. Missing values stay blank.
Inventories without printing details use the two-column format. The same
card can have several rows with different details, which count together
toward a playset. Exports
preserve these rows and subsequent additions preserve their details.

Curiosa imports use the bundled catalog to resolve names, printed aliases
and slugs. Conflicting identities need review. Copy the supplied edition,
finish, product, date and notes. Derive a printing ID only when the supplied
edition, finish or product gives a single matching printing. Retain reported
details even when the catalog cannot identify an exact printing.

Imports replace the selected profile's snapshot after confirmation. Preview
runs locally before any Library writes. The first import creates the final
CSV directly. Replacement uses the existing version check, backup and
readback. Readback verification compares quantities and printing details.

Inventory adjustments use the same CSV row schema for exact removals and
additions. `preview-adjust --remove FILE --add FILE` is read-only and returns
the before/after quantities, changed printing rows and a digest binding the
resulting snapshot to the current inventory ID, version and content hash.
Either file may be omitted. Removals must be a subset of the existing rows;
an identity or printing correction can remove and add rows atomically.
After confirmation, `begin adjust` and `adjust --preview-digest DIGEST` with
the same files bind the approved result to the transaction. `prepare`
validates that digest again and follows the existing backup and commit
protocol. An adjustment can remove the last copy without deleting the
inventory; ordinary imports still require a nonempty snapshot.

The host resolves the private Library folder by name and parent ID on each
visit. The default profile uses the following layout. Additional profiles
repeat the same layout under `profiles/<slug>/` inside this folder.

```text
sorcery-collection-agent/
├── inventory.csv
├── preferences.json
└── internal/
    ├── state.json
    └── backups/<transaction>.bak
```

Create optional files and folders on demand. The skill stages inventory,
preferences and state as current.csv, preferences.json and session.json in the
temporary data/ directory. The bundled catalog stays in the plugin.
Read-only discovery never creates folders. Reconcile duplicate names or
orphaned state before writing. A verified inventory, including an empty
one, completes setup. An explicit request to start a collection by cataloging
cards authorizes initial creation, but not recording the cards without
confirmation.

### ADR 4 — Name-based policy

Count every owned finish and edition toward one playset per canonical name.
Curiosa imports preserve printing details and aggregate counts by canonical
name for playset calculations. Tokens are excluded. Prefer Standard
printings in the configured expansion order, then Promo and finally Alpha. If no Standard
printing exists, use the same set order across available finishes. This
stable priority approximates accessibility without polling market listings.
Include all exclusive identities. A default playset is one Avatar or Unique,
two Elites, three Exceptionals or four Ordinaries. Per-name targets override profile rarity targets, which override the defaults.
Price selection never changes copy targets.

### ADR 5 — One active batch and recoverable writes

The single-collector workflow favors a small state file over a database.
Transaction IDs, expected versions, backups, full snapshots and readback
protect against stale plans and replay. Temporary execution storage is disposable.

### ADR 6 — Separate public data from private counts

Ship the catalog and fetch TCGCSV prices only for requested sets during
monetary tasks. Every rarity uses an individual Normal quote in USD cents.
An absent or ambiguous quote stays unpriced. Never substitute another metric.

Standalone price lookup does not read inventory or transaction state.
Run `library.py - - prices FILE --sets-only` to resolve requested names and
reference sets, refresh those sets with sync_prices.py, then run
`library.py - - prices FILE` for unit and line prices, source metadata and
totals. Quantities come from the query CSV, not owned counts or targets.
Only fresh reference-printing market quotes are used; specific editions,
foil prices and manual offer estimates are outside this lookup.

The profile supports optional per-card and rarity targets and a single TCGplayer field,
for example `{"rarityTargets":{"Ordinary":5,"Exceptional":4},"targets":{"Fireball":3},"priceField":"marketPrice"}`.
Resolve `priceField` from temporary `pricing-session.json`, then
`preferences.json`, then `lowPrice`. See `PRICE_FIELDS` in sorcery.py.
Session-only custom calculations cannot become profile settings.

Use a fresh temporary data directory per chat and profile. Reuse bulk
responses within that session by source timestamp. Derived quotes also
require the same catalog version and price field. Keep quotes, manual
amounts and monetary results out of Library, transaction state and releases.
Recompute prices when preparing a purchase and review any changed terms.

### ADR 7 — Manual distribution during the pilot

GitHub Releases distributes the ZIP. A private installation is a separate
copy. Directory submission is a later decision. Test installation in a second
account, catalog and price access, photo and dictated input, and a partial
purchase in a disposable profile. In a fresh chat check the same file ID,
new version and exact quantities. Exercise conflicting writes and recovery.
Local tests cannot establish mobile permissions or host behavior.


### ADR 8 — Ship one versioned card catalog

The [catalog](plugin/skills/collection/data/catalog.json) is a read-only
Python input resolved relative to the installed skill. Every profile uses
the same file. Onboarding, matching, inventory validation and gap reports
work offline. A plugin upgrade delivers new cards. Prices and user
preferences have separate lifecycles.

| Object | Fields and meaning |
| --- | --- |
| metadata | schemaVersion defines the JSON contract. catalogVersion identifies a snapshot independently of plugin releases. generatedAt is UTC. source identifies the official API. |
| sets[code] | Official name and reviewed tcgplayerGroupIds array. Codes are strings with leading zeros. An empty array means mapping pending. |
| cards[slug] | Canonical name, type, category, nullable engine rarity and printings. Slugs key the catalog. Inventory CSVs still use canonical names. |
| printings[] | Official id, set code, finish, product and nullable tcgplayerProductId. A null ID means no unambiguous match. |

Preserve all official names and printings, including tokens, Alpha, Promo
and alternative finishes. The policy projection selects an eligible Standard
printing in set priority order. Category Token always wins over rarity.
Avatar is a target class. Rarity comes from the card engine. Each printing
refers to one set. A distribution channel such as Dust belongs in product.
A card can have both a promo printing and an eligible regular printing.
Count all copies together. Optional printedName aliases on printings are
curated in update_catalog.py and must resolve to one canonical identity.

During generation, join TCGCSV category 77 by reviewed group, exact name
(with the Foil label removed for foils), finish and promo channel. Leave
ambiguous IDs null. During daily pricing, verify mapped IDs against the
regular product feed. For unmapped names retain the exact regular matching
rules. Ignore price caches from other catalog versions.

#### Update policy

Check the [official catalog](https://api.sorcerytcg.com/) before each
release, at a new set launch and monthly between launches. Review official
promo announcements and [Dust Reward releases](https://sorcerytcg.com/news/the-sorcery-shop-is-back-online)
as additional triggers. These checks are maintainer tasks.

| Event | Action |
| --- | --- |
| New set | Check official code, finish, name and pricing group. Review SETS and insert regular sets before Promo and Alpha. Test reprints and price coverage. |
| New promo or Dust reward | Refresh when the official API lists the printing. Preserve its exact set and product. Review new slugs separately from alternate versions of existing names. |
| Store listing precedes API | Record the discrepancy for follow-up. Wait for official metadata before adding the printing. Restocks and price changes alone require no catalog release. |
| Correction or removal | Inspect slug, name and printing changes. Resolve inventory compatibility before accepting a rename, disappearance or eligibility change. |

Ship a patch promptly for a missing eligible name, token correction or
change affecting matching, prices or inventory safety. Batch cosmetic and
promo-only additions with the next plugin release. A new store listing
never automatically expands regular collection goals.

#### Maintainer workflow

1. Run `python3 update_catalog.py` to download public inputs to ignored
   data/build/ and preview changes. Reuse them with `--offline` for the same
   daily snapshot. Check the printed group names against the GROUPS mapping.
2. Review the delta. Update mappings for new groups and re-fetch missing
   inputs as needed. Review commercial matches and permissions before public
   redistribution. Keep raw feeds and images outside the package.
3. Run `python3 update_catalog.py --offline --write YYYY.MM.N` with a new
   snapshot version. Inspect the catalog diff and run the offline tests.
4. Bump the plugin version, rebuild and test the ZIP in an empty workspace.
   Verify that a previous inventory still loads and that a fresh profile
   can run inspect without downloading a catalog.

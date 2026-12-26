# Developer guide

Sorcery Collection Agent handles end-to-end collecting tasks. The pilot
ships as a skills-only ChatGPT plugin.

## Development and release

Use Python 3.10+ with the standard library. Run from the repository root.

```sh
python3 -m unittest
python3 build_plugin.py
```

Tests run offline with synthetic inputs. Plugin tests extract a fresh ZIP
and invoke the bundled scripts in subprocesses.

Set the version in [plugin.json](plugin/plugin.json). The builder packages
an explicit allowlist of the manifest, icon, skill, three scripts and MIT
license into dist/. Inspect the archive with `python3 -m zipfile -l PATH`.
Publish the tested ZIP as an asset on the matching GitHub tag. GitHub's
automatic source archives lack the assembled plugin layout. Keep all
personal data, photos, credentials and downloaded datasets out of Git.

## Architecture

The [collection skill](plugin/skills/collection/SKILL.md) directs the host.
The host understands photos and language, manages permissions and transfers
files between Library and a temporary workspace. The bundled
[Library adapter](plugin/skills/collection/scripts/library.py) consumes
the observed ID, version and local CSV. It returns JSON receipts and
staged output. [sorcery.py](plugin/skills/collection/scripts/sorcery.py) implements collection rules,
validation and planning. [sync_prices.py](plugin/skills/collection/scripts/sync_prices.py)
builds offline price data from public bulk snapshots.

### Transaction lifecycle

For initial setup, the host checks exact filenames before and after ordinary
Library creation and verifies the returned ID, version and contents. This
detects visible duplicates but cannot guarantee atomic uniqueness across
concurrent sessions. Use a single setup session per profile. On ambiguous
creation, retry reads only. Existing files still require version checks.

1. Resolve one profile CSV and state file. Check identity and read the latest
   versions. Bind an open transaction to inventory ID, version and digest.
2. Capture named segments or preview a complete snapshot. Corrections replace
   a segment. Each mutation persists state with an expected-version check.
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

### ADR 2 — Single plugin source tree

Keep matching, validation, counts, prices and writes in standard-library
Python. The plugin/ directory mirrors the ZIP layout. The builder adds
the repository license and preserves script paths. The model handles
ambiguous evidence with the collector before committing changes.

### ADR 3 — One authoritative CSV per profile

ChatGPT Library provides cross-chat persistence. Each row contains
card_name and a positive integer quantity. CSV is portable and auditable,
but loses printing, finish, condition and provenance. Curiosa imports replace
counts after review. External account linking and automatic mirrors are deferred.

### ADR 4 — Name-based policy

Canonical names unify reprints. Prefer Beta, then the configured set order.
Exclude tokens by category and known aliases. Use regular cards and configurable
targets, including the binder copy. Reports measure progress toward those
targets. Checking the contents of a sealed product requires a separate deck list.

### ADR 5 — One active batch and recoverable writes

The single-collector workflow favors a small state file over a database.
Transaction IDs, expected versions, backups, full snapshots and readback
protect against stale plans and replay. Temporary execution storage is disposable.

### ADR 6 — Separate public data from private counts

Validate catalog refreshes and reuse cached data. Price eligible individual
cards from exact regular Low matches and estimate others by set and rarity.
Use integer USD cents. Leave missing prices explicit. Network access may
vary by host. Preserve manual overrides and exclude third-party data from releases.

### ADR 7 — Manual distribution during the pilot

GitHub Releases distributes the ZIP. A private installation is a separate
copy. Directory submission is a later decision. Test installation in a second
account, catalog and price access, photo and dictated input, and a partial
purchase in a disposable profile. In a fresh chat check the same file ID,
new version and exact quantities. Exercise conflicting writes and recovery.
Local tests cannot establish mobile permissions or host behavior.

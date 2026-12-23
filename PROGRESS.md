# Validation log

## 2026-12-23

- M0 desktop baseline passed four tests. Official catalog sync returned
  1,156 names. No Baldassare's Adventures identifier appeared.
- TCGCSV category 77 returned five applicable groups. The identified sync
  client read the 20:06 UTC build. Normal and Foil were distinct. No direct
  set/rarity aggregate was found in the tested feeds. Local processing
  produced 548 individual quotes and eight averages. A simulated empty
  collection left 11 individual lines unpriced. Review unmatched names and
  variants before widening matching. Redistribution rights remain unverified.
- M1 implemented local planning, sealed sorting, grouped completion, manual
  and bulk pricing, snapshot mapping, confirmation, backups and verification.
  Offline tests cover policy and failure paths. A disposable desktop CLI run
  imported five names, read Fireball at one, previewed and added two, then
  checked three copies and one current inventory across separate processes.
- Validated the native Curiosa CSV preview against a real export and checked
  per-name totals independently. Regression tests use synthetic data only.
- Still needed: validate recognition with real photos. Video remains untested.

## Mobile experiment (not run)

Use a disposable workspace and a minimal skill with the packaged scripts.
Record phone OS, plan eligibility, installation, Python availability,
filesystem and network access. In chat one save a two-column CSV with one
each of Avalon, Battlemage, Waveshaper, Scorched Earth and Fireball. Import
and confirm it. In a new chat locate the file without relying on memory,
read one Fireball, plan two more and confirm once. In a third chat verify
one current inventory, three Fireballs and seven total copies. On a separate
disposable copy simulate a failed write, check backup recovery and reject
replay. Desktop results do not establish mobile persistence or plugin support.

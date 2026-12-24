# Sorcery Collection Agent

Plan Sorcery purchases, sort regular booster pulls and find collection gaps.
Runs locally on Ubuntu with Python 3.10+ and the standard library.

Start with `python3 sorcery.py sync`. Then preview a snapshot with
`python3 sorcery.py import data/start.csv` or explicitly start from scratch
with `python3 sorcery.py init --empty`. Keep all personal files in `data/`.

See [workflow](WORKFLOW.md) for confirmation, pricing and recovery, and
[progress](PROGRESS.md) for validation and limitations. Test offline with
`python3 -m unittest`.

## ChatGPT pilot

Run `python3 build_plugin.py` to create the manual installation ZIP in
`dist/`. Use the release ZIP for plugin installation. The build includes
the same collection and pricing scripts used locally. The plugin uses
a separate private Library CSV and versioned batch state. Start with a
disposable profile and verify a confirmed change in a fresh conversation.
See [pilot instructions](plugin/skills/collection/SKILL.md).

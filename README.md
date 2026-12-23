# Sorcery Collection Agent

Plan Sorcery purchases, sort regular booster pulls and find collection gaps.
Runs locally on Ubuntu with Python 3.10+ and the standard library.

Start with `python3 sorcery.py sync`. Then preview a snapshot with
`python3 sorcery.py import data/start.csv` or explicitly start from scratch
with `python3 sorcery.py init --empty`. Keep all personal files in `data/`.

See [workflow](WORKFLOW.md) for confirmation, pricing and recovery, and
[progress](PROGRESS.md) for validation and limitations. Test offline with
`python3 -m unittest`.

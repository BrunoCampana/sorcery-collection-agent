# Sorcery Collection Agent

Plan purchases, sort booster pulls and find missing Sorcery cards by name.
Requires Python 3.10+ and no third-party packages.

Run from the repository root with a fresh inventory.

```sh
python3 sorcery.py sync
[ -e data/collection.csv ] || printf 'card_name,quantity\n' > data/collection.csv
[ -e data/offer.csv ] || printf 'card_name,quantity\nAvalon,1\nFireball,4\n' > data/offer.csv
python3 sorcery.py plan data/offer.csv
python3 sorcery.py apply --exclude Avalon
python3 sorcery.py missing --set Beta --rarity Unique
```

Each plan replaces the pending one. Apply only after checking the purchase.
Keep private CSVs in `data/`. See [workflow notes](WORKFLOW.md) for pricing and scope.

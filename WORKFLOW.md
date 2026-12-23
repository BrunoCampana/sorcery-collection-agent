# Local workflow

Use UTF-8 CSV with exactly two columns, card_name and quantity. Convert external
exports first. Each occurrence counts. Keep one active batch at a time.
Use plan for offers and sealed pulls. Review take and surplus before apply.
Repeat --exclude for multiple names. Back up the inventory before editing it.

The official catalog supplies names and rarities. Beta takes precedence for
reprints. Alpha, promos and non-avatar entries without rarity are excluded.
Assume regular cards. Targets are 1 Avatar, 1 Unique, 2 Elite, 4 Exceptional
and 5 Ordinary. Named Exceptional quotes above $2 reduce that target to 3.

Optional data/prices.json uses integer USD cents. Illustrative values only:

```json
{"averages":{"Beta":{"Ordinary":10,"Exceptional":30}},
 "low":{"Avalon":339},"targets":{"Fireball":4}}
```

Enter Low quotes for Uniques and Elites. Only add individual Exceptional
quotes on explicit request. Missing prices leave total_cents null.
Automatic price retrieval, native Curiosa imports and mobile persistence
are future work. Run tests with python3 -m unittest.

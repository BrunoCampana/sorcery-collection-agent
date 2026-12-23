---
name: sorcery
description: Compare Sorcery card offers or booster photos with a local inventory, record confirmed purchases and report missing cards.
---
Run python3 sorcery.py from the project root. Read WORKFLOW.md first.
Sync the catalog if absent. Never initialize over an existing collection.
For regular card photos, count each visible copy across all images. Ask about
uncertain names. Write a fresh two-column offer under data/ and run plan.
Show take, surplus, quoted subtotal and unpriced cards in the user's language.
Use missing for completion queries. Never quote missing prices as zero.
Apply only the user's confirmed batch, passing each omitted name via --exclude.
Check data/collection.csv after applying. Never publish personal data.

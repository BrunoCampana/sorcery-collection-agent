# Sorcery Collection Agent

_An AI agent that catalogs your Sorcery TCG cards and keeps your inventory up to date._

Spend less time cataloging cards and managing your inventory. Send a photo, dictate card names or paste a list. The agent counts every copy in the batch, checks what you already own and updates your inventory once you confirm what to keep.

Ask the agent to use your inventory to evaluate an offer, find gaps in your playsets or estimate how much it would cost to complete your collection.

## What it can do

- [Catalog cards from photos, dictation or text](#catalog-cards-from-photos-dictation-or-text)
- [Check an offer and catalog your purchase](#check-an-offer-and-catalog-your-purchase)
- [Catalog your booster pulls](#catalog-your-booster-pulls)
- [Correct or remove cards](#correct-or-remove-cards)
- [Look up card prices](#look-up-card-prices)
- [Look up cards you own](#look-up-cards-you-own)
- [Find missing cards and estimate the cost to finish](#find-missing-cards-and-estimate-the-cost-to-finish)
- [Import or export your inventory](#import-or-export-your-inventory)

## Getting started

The agent is currently available only as a ChatGPT plugin. You’ll need ChatGPT Plus or a higher-tier plan to use it.

#### Installation

We plan to submit the plugin to OpenAI so you can install it directly from the ChatGPT plugin directory. For now, follow these steps to install it manually.

1. Open the [latest GitHub release](https://github.com/BrunoCampana/sorcery-collection-agent/releases/latest).
2. Under **Assets**, download the plugin ZIP (for example, **sorcery-collection-agent-0.2.1.zip**).
3. In ChatGPT on the web, open **Plugins → Add ZIP file** and upload the ZIP you downloaded.
4. Select **Connect** and follow the prompts.
5. Open a new chat, type `@sorcery-` and select **Sorcery Collection Agent**. Try asking *“Help me start cataloging my collection.”*

#### Update to a newer version

If you installed the plugin from a ZIP file, you’ll need to update it manually.

1. Download the plugin ZIP from the [latest GitHub release](https://github.com/BrunoCampana/sorcery-collection-agent/releases/latest).
2. In ChatGPT on the web, open **Plugins** and select **Sorcery Collection Agent** to view its details.
3. Select **Upload new version**, choose the ZIP you downloaded and follow the prompts.

If you don’t see **Upload new version**, check the [ChatGPT plugin help page](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt).

#### Initial setup

1. The agent checks for your inventory in the `sorcery-collection-agent` folder of your ChatGPT Library. If you already have one, it is ready to use, even if it contains no cards.
2. If you are new, the agent introduces its main tasks and offers to start an empty collection or import a CSV. You can use a Curiosa export or a spreadsheet saved as CSV with two columns named `card_name` and `quantity`. You can also ask to start your collection by cataloging cards directly.
3. For an import, review the counts and any skipped or unfamiliar cards. Confirm when the preview looks right.
4. The agent verifies your inventory and reports the total number of copies and distinct card names.

#### How to use it

Select the plugin, attach a photo and try *“Help me catalog these cards.”* If the cards are for sale, ask *“A friend offered me these cards. Which ones do I need?”* See [Tasks](#tasks) for more examples.

## How it works

- **Cataloging.** The agent checks names against the official Sorcery card catalog, asks about unclear names and records the copies you confirm in your inventory.
- **Cost.** The plugin is free. You need a ChatGPT Plus subscription or higher, and your plan’s usage limits apply.
- **Storage.** Your inventory is a digital record of the cards in your collection and how many copies you own. The agent saves it as a CSV file in your ChatGPT Library and reads it again in new chats.
- **Privacy.** Only ChatGPT has your data (your collection). No other application will access it.
- **Portability.** You can export your inventory as a CSV file and import it again later. A confirmed import replaces the inventory for that profile.
- **Counting.** All editions and finishes count toward one playset per card. For example, Apurrentice Wizard counts as Apprentice Wizard. Tokens are ignored.
- **Goals.** By default, the agent aims for one playset of every card. That means one Avatar or Unique, two Elites, three Exceptionals and four Ordinaries per name.
- **Editions.** The agent prefers regular sets for purchases, includes exclusive promos such as the Dust Courts and uses Alpha when it’s the only standard printing.
- **Prices.** The agent checks each card individually in USD using TCGplayer Low by default. It lists missing prices separately.
- **Preferences.** Ask “Use Market for this chat” or “Make Market my default.” Set targets by rarity or card. Try “Save a target of five copies per Ordinary and four per Exceptional so I can keep one in my binder.” Individual card targets take priority.
- **Updates.** The agent handles one batch at a time. It asks for confirmation before updating your inventory, backs up the previous counts and verifies the new ones.
- **Data sources.** The agent uses the [official Sorcery API](https://api.sorcerytcg.com/api/cards) for the card catalog and [TCGCSV](https://tcgcsv.com/docs) for daily TCGplayer prices.

## Tasks

### Catalog cards from photos, dictation or text

1. Say *“Help me catalog these cards.”*
2. Send photos, dictate names or type a list. Overlap cards to save space while keeping every name visible, including the bottom edge of sites.
3. Keep sending photos or dictating names for the same batch. Point out any retakes and tell the agent when you’re done.
4. The agent counts every copy in the batch and preserves any printing details you provide.
5. Check the quantities and confirm which copies to record. The agent adds them to your inventory and verifies the new counts.

### Check an offer and catalog your purchase

1. Send the offer and ask *“Which cards should I buy and how much would they cost?”*
2. The agent compares the offer with your inventory and copy targets. It lists how many to buy, which extras to skip, prices and a subtotal.
3. After buying, say which copies you purchased, including any extras, and share the agreed price if you want it reflected in the summary.
4. The agent records every confirmed copy with any printing details you provided. It verifies your inventory and reports the agreed amount when supplied.

### Catalog your booster pulls

1. Say *“I opened these boosters. Help me decide what to keep and catalog those cards.”* Attach photos or dictate the pulls.
2. The agent checks your inventory and suggests which copies to put in your binder, which to store in your playset boxes and which to resell.
3. Confirm which copies to record. You can include spare copies you plan to keep.

### Correct or remove cards

1. Say *“I sold two Fireballs. Remove them from my inventory.”* or *“Correct my Fireball count to three.”*
2. The agent checks what you own and asks which printings are affected when needed. Review the proposed quantities and printing corrections.
3. Confirm the adjustment. The agent updates only the affected cards and verifies your inventory.

### Look up cards you own

1. Ask *“How many copies of Fireball and Avalon do I have?”*
2. The agent checks your latest inventory and reports the count for each card.

### Look up card prices

1. Ask *“How much do three Fireballs and one Avalon cost?”* or ask for the price of a full playset.
2. The agent looks up the Normal reference printing of each card, shows individual prices in USD and totals the requested copies. You do not need an inventory.

### Find missing cards and estimate the cost to finish

1. Ask *“Which Beta Elites am I missing?”* or *“How much would it cost to complete my collection?”*
2. The agent checks your inventory against the official card catalog and your copy targets. It groups missing copies by set and rarity and includes prices when requested.
3. Ask *“Which cards am I missing entirely?”* to see only missing first copies. A complete preconstructed deck can still fall short of your copy targets.

### Import or export your inventory

1. To import, attach your CSV and say *“Show me how importing this file would change my inventory.”*
2. The agent keeps any printing details in your Curiosa or plugin export. Review the preview, resolve unfamiliar names and confirm to save. If you already have an inventory, the import replaces it.
3. To export, ask *“Export my inventory as a CSV file.”* The agent verifies the latest counts and gives you a downloadable copy named `sorcery-collection-YYYY-MM-DD.csv`.

## For developers

See the [developer guide and architecture decisions](DEVELOPERS.md).

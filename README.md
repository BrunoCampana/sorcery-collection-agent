# Sorcery Collection Agent

An AI agent that manages your Sorcery TCG collection for you. It saves you time by taking care of repetitive tasks like counting duplicate cards, checking offers against your collection and recording what you keep.

## What it can do

- [Catalog cards from photos, dictation or text](#catalog-cards-from-photos-dictation-or-text)
- [Check an offer and price a purchase](#check-an-offer-and-price-a-purchase)
- [Sort booster pulls](#sort-booster-pulls)
- [Look up cards you own](#look-up-cards-you-own)
- [Find missing cards and estimate the cost to finish](#find-missing-cards-and-estimate-the-cost-to-finish)
- [Import or export your collection](#import-or-export-your-collection)

## Getting started

### ChatGPT plugin

#### Prerequisites

- **ChatGPT Plus or higher.** Processing card photos and large batches uses enough tokens that the project requires Plus as a minimum for regular use.
- Access to plugin ZIP uploads, Library files and Python execution. Check for **Add ZIP file** under **Plugins** on [ChatGPT web](https://chatgpt.com/).
- A browser for installation. On a phone, open ChatGPT in your browser for this step. You can then use the plugin in the ChatGPT app on the same account where supported.

#### Installation

1. Open the [latest GitHub release](https://github.com/BrunoCampana/sorcery-collection-agent/releases/latest).
2. Under **Assets**, download the plugin ZIP (for example, **sorcery-collection-agent-0.2.0.zip**). Keep it zipped. GitHub's two **Source code** downloads are for developers.
3. In ChatGPT on the web, open **Plugins → Add ZIP file**, choose the downloaded ZIP and follow the prompts.
4. Open a new chat, select **Sorcery Collection Agent** from the plugins menu and send *“Help me set up my collection.”*

For a newer release, download the new ZIP and open your existing plugin’s details and select **Upload new version** when available. Imported copies receive updates manually. [ChatGPT plugin help](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt)

#### Initial setup

1. The agent checks for an existing collection and guides you through setup in your language.
2. Choose to start empty, resume an existing collection or upload a CSV. You can use a Curiosa export or a spreadsheet saved as CSV with two columns named `card_name` and `quantity`.
3. For an import, review the counts and any skipped or unfamiliar cards. Confirm when the preview looks right.
4. The agent verifies the saved collection and reports your total copies and distinct card names.

#### How to use it

Select the plugin and describe what you want in your own words. Try *“A friend offered me these cards. Which ones do I need?”* and attach a photo. See [Tasks](#tasks) for more examples.

## How it works

- **Cost.** The plugin is free. You need a ChatGPT Plus subscription or higher, and your plan’s usage limits apply.
- **Storage.** Your collection lives in a CSV file in your ChatGPT Library. The agent reads it again in new chats.
- **Privacy.** The plugin processes your collection inside ChatGPT. Public catalog and price requests contain no inventory data. The project maintainer receives no copy of your collection.
- **Portability.** You can download a CSV copy and import it again later. A confirmed import replaces the collection for that profile.
- **Counting.** Regular cards with the same name count together across editions. Tokens are ignored. The Curiosa importer skips foils and promotional sets.
- **Goals.** The default targets include your binder copy. They are one Avatar or Unique, two Elites, four Exceptionals and five Ordinaries per name.
- **Prices.** The agent uses regular TCGplayer Low prices in USD for Avatars, Uniques and Elites, and set averages for Ordinaries and Exceptionals. It lists missing prices separately.
- **Exceptions.** You can request individual pricing for specific Exceptionals. Their target drops to three when the individual Low exceeds $2.
- **Updates.** The agent handles one batch at a time, asks before recording changes, saves a backup and checks the result.

## Tasks

### Catalog cards from photos, dictation or text

1. Say *“Help me catalog these cards and keep the copies I need.”*
2. Send photos, dictate names or type a list. Overlap cards to save space while keeping every name visible, including the bottom edge of sites.
3. Send more batches as needed. Say when a photo replaces an earlier one and when you are finished.
4. The agent adds repeated names together and asks about unclear titles.
5. Check the proposed quantities and confirm what to keep. The agent records those copies and verifies the new counts.

### Check an offer and price a purchase

1. Send the offer and ask *“Which cards should I buy and how much would they cost?”*
2. The agent compares the offer with your goals and shows quantities to buy, extras to skip, prices and a subtotal.
3. After buying, say what you purchased, for example *“I bought everything you suggested except Avalon.”*
4. The agent recalculates the amount and records only the confirmed purchase.

### Sort booster pulls

1. Say *“I opened these boosters. Help me sort the cards.”* Attach photos or dictate the pulls.
2. The agent shows what goes in your binder, what goes in your playset boxes and what you can resell.
3. Confirm the cards you kept. The agent adds them to your collection and leaves out the resale pile.

### Look up cards you own

1. Ask *“How many copies of Fireball and Avalon do I have?”*
2. The agent checks the latest saved collection and returns the count for each name.

### Find missing cards and estimate the cost to finish

1. Ask *“Which Beta Elites am I missing?”* or *“How much would it cost to complete my collection?”*
2. The agent groups missing copies by set and rarity and includes prices when requested.
3. Ask *“Which cards have I never collected?”* to see only missing first copies. A complete preconstructed deck can still fall short of your copy targets.

### Import or export your collection

1. To import, attach your CSV and say *“Preview this collection.”*
2. The agent shows additions, removals and exclusions. Resolve unfamiliar names and confirm the replacement.
3. To export, ask *“Give me a CSV copy of my collection.”* The agent checks the latest file and gives you a downloadable copy.

## For developers

See the [developer guide and architecture decisions](DEVELOPERS.md).

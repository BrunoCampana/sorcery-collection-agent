# Architecture review of Sorcery Collection Agent

> This review describes the 0.3.0 development snapshot. File sizes, line references, test results, and descriptions of current behavior refer to the working tree at the time of the review. The proposed layouts and features are examples for future work.

**The current architecture fits this stage of the project and has room to grow.** I would finish this phase without refactoring.

A few parts of the system already concentrate enough responsibilities that continuing to extend them in the same way will make maintenance progressively harder.

The main architectural decisions are sound. Most of the problems I anticipate concern **internal organization and modularity** and should be relatively inexpensive to address later.

I reviewed the implementation, including the other agent's latest changes, and ran the test suite. All 45 tests passed.

## 1. What are the main architectural elements?

I would describe the design as **a layered architecture organized around use cases, with conversational orchestration**.

One distinctive feature is that a language model interprets part of the execution logic at runtime.

```mermaid
flowchart TD
    U["User"] --> H["ChatGPT"]
    H --> S["SKILL.md<br/>Conversational workflows"]
    S --> L["library.py<br/>Application logic"]
    L --> D["sorcery.py<br/>Domain logic"]
    S --> P["sync_prices.py<br/>External integration"]
    P --> T["TCGCSV"]
    P --> D
    D --> C["catalog.json"]
    L --> W["Temporary workspace"]
    H <--> W
    H <--> DB["ChatGPT Library<br/>Persistent storage"]
```

### 1.1. Conversational layer — SKILL.md

[SKILL.md](../plugin/skills/collection/SKILL.md) had 425 lines at the time of review.

This is the most distinctive part of the project's architecture. It directs the agent to perform the following tasks.

- Identify the user's intent.
- Select the appropriate use case.
- Interpret photos, speech, and natural language.
- Guide the conversation.
- Ask for clarification.
- Request confirmation.
- Coordinate script execution.
- Coordinate access to persistent storage.
- Present results.

The skill has two main sections.

#### Workflows

Each section represents a group of related use cases.

| Workflow | Responsibility |
|---|---|
| Start or resume | Onboarding and resuming work |
| Import inventory | Inventory imports |
| Export inventory | Inventory exports |
| Check holdings and missing cards | Checking ownership and identifying gaps |
| Look up card prices | Price inquiries |
| Catalog cards and sort pulls | Cataloging and sorting booster pulls |
| Correct or remove cards | Corrections and removals |
| Evaluate offers and record purchases | Evaluating and recording purchases |
| Manage preferences | Managing user preferences |

#### Shared rules

These describe behavior shared across use cases.

| Shared rule | Responsibility |
|---|---|
| Card identity and goals | Card identity and copy targets |
| Batch capture | Incremental capture |
| Pricing | Pricing policy |
| Profile discovery | Locating user data |
| Creating a new Library file | Safe file creation |
| Existing files and batch state | State management |
| Commit protocol | Persistence and recovery |

**Assessment — Good conceptual organization.** The project successfully expresses a use-case-oriented architecture at this layer.

### 1.2. Application layer — library.py

[library.py](../plugin/skills/collection/scripts/library.py) had 419 lines.

Its responsibilities extend well beyond what the name suggests for a Library adapter. It acts as the application's coordination layer.

- Expose operations through a command-line interface.
- Validate preconditions.
- Coordinate domain operations.
- Manage the transaction lifecycle.
- Prepare inventory changes.
- Validate results.
- Manage preferences.
- Generate JSON responses for the agent.

The exposed operations form an internal API.

```text
inspect
lookup
missing
prices
export
preferences

preview-import
preview-adjust

begin
capture
snapshot
adjust
plan
prepare
verify
resume
abandon
```

Having the skill interact with scripts through defined commands, validated inputs, and structured outputs was a particularly good decision. It establishes a relatively stable contract between the language model and the Python code.

**Assessment — Sound architectural idea.** The implementation is beginning to concentrate too many responsibilities in one place.

### 1.3. Domain layer — sorcery.py

[sorcery.py](../plugin/skills/collection/scripts/sorcery.py) had 349 lines.

It contains most of the knowledge specific to collecting Sorcery cards.

- How many copies make up a playset.
- Which cards are eligible.
- How to handle tokens.
- How to identify reprints.
- How to resolve alternate names.
- How to calculate missing quantities.
- How to evaluate offers.
- How to divide cards among the binder, boxes, and surplus.
- How to calculate prices.
- How to validate inventories.

The module also handles technical concerns such as file I/O and serialization.

One of the project's best decisions was to put deterministic rules in Python. For example, the model can interpret an offer as containing four copies of Fireball. The code then calculates how many to buy based on the inventory and copy targets.

This provides several benefits.

- Reproducibility.
- Testability.
- Consistency across conversations.
- Less dependence on model capability.
- Lower risk of arithmetic errors.

**Assessment — Very good architectural decision.** Some responsibilities could be separated later.

### 1.4. External integration layer — sync_prices.py

[sync_prices.py](../plugin/skills/collection/scripts/sync_prices.py) had 122 lines.

It handles the TCGCSV integration and has a well-defined set of responsibilities.

- HTTP communication.
- Data downloads.
- Caching.
- Response validation.
- Product identification.
- Price extraction.

The rest of the system consumes the output of this integration. This separation is especially relevant to future integrations with Pudge Pit and other services.

**Assessment — Good separation of responsibilities and a pattern worth preserving.**

### 1.5. Persistence

The project distinguishes three categories of data.

| Category | Examples | Lifetime |
|---|---|---|
| Bundled data | `catalog.json` | Plugin release |
| Persistent data | `inventory.csv`, `preferences.json`, `state.json` | User account |
| Temporary data | Quotes, intermediate files, proposed changes | Invocation or conversation |

This separation is healthy. The per-profile storage layout also leaves room for growth.

```text
sorcery-collection-agent/
├── inventory.csv
├── preferences.json
├── internal/
│   ├── state.json
│   └── backups/
└── profiles/
    └── another-profile/
        ├── inventory.csv
        ├── preferences.json
        └── internal/
```

Another important element is the project's own transaction protocol.

```mermaid
stateDiagram-v2
    [*] --> Open: begin
    Open --> Open: capture / plan / adjust
    Open --> Prepared: prepare
    Open --> Abandoned: abandon
    Prepared --> Prepared: resume
    Prepared --> Verified: verify
    Verified --> [*]
    Abandoned --> [*]
```

The Library operations used here do not provide a single atomic transaction across all files. The project implements several important safeguards.

- Version checks.
- File identity checks.
- Content hashing.
- Transaction identifiers.
- Backups.
- Readback verification after writes.
- Recovery from interrupted operations.

For a project of this size, I consider this part **particularly well thought out**.

### 1.6. Development infrastructure

Several elements live outside the plugin runtime.

| File | Responsibility |
|---|---|
| [build_plugin.py](../build_plugin.py) | Packaging and distribution |
| [update_catalog.py](../update_catalog.py) | Catalog generation and updates |
| [test_sorcery.py](../test_sorcery.py) | Domain tests |
| [test_plugin.py](../test_plugin.py) | Integration tests for the packaged plugin |
| [DEVELOPERS.md](../DEVELOPERS.md) | Technical documentation and architectural decisions |
| [README.md](../README.md) | Product documentation |

Two decisions stand out.

- Integration tests run scripts extracted from a ZIP built by the same process used for distribution.
- The project maintains eight Architecture Decision Records (ADRs) explaining the reasoning behind major technical decisions.

This makes it much easier to resume development in future sessions, especially when AI agents perform much of the implementation.

## 2. Can the architecture support the expected growth?

| Area of growth | Current position | Future risk |
|---|---|---|
| Add detail to existing use cases | 🟢 Good | Medium |
| Add read-only use cases | 🟢 Very good | Low |
| Add transactional use cases | 🟡 Fair | High |
| Add independent persistent data | 🟢 Good | Low |
| Evolve existing data formats | 🟡 Fair | High |
| Add independent scripts | 🟢 Very good | Low |
| Add external integrations | 🟢 Good | Medium |
| Keep agent instructions consistent | 🟡 Fair | High |
| Test business rules | 🟢 Very good | Low |
| Test conversational behavior | 🟡 Limited | High |

The following sections examine the four areas of growth in detail.

## 3. Adding detail to existing workflows

**Current position — Good, with one important caveat.**

Suppose we want offer evaluation to handle more situations.

- Offers with individual card prices.
- Percentage discounts.
- Lots that must be purchased in full.
- Purchases in different currencies.
- Valuation of damaged cards.
- Sellers with a minimum purchase amount.
- Buying extra copies for trading.
- Comparing competing offers.

The architecture already provides a natural home for each kind of behavior.

| Behavior | Implementation |
|---|---|
| Understand the user's intent | `SKILL.md` |
| Ask whether the lot can be split | `SKILL.md` |
| Calculate the discount | `sorcery.py` |
| Evaluate value for money | `sorcery.py` |
| Coordinate the purchase selection | `library.py` |
| Record the purchase | Existing transaction protocol |

The main concern is that one skill file contains every workflow.

### Risk 1 — Excessive growth of SKILL.md

The file currently has 425 lines. If each of the nine workflows gained another 100 lines of detail, the file would reach about 1,325 lines before adding any new workflows.

In a conventional application, file size would primarily be a maintenance concern. An AI agent introduces an additional issue. The model must interpret and apply these instructions during execution.

As instructions grow longer and more interdependent, the model may be more likely to make several kinds of mistakes.

- Overlook a relevant instruction.
- Apply a rule from a different workflow.
- Confuse exceptions.
- Skip a validation step.
- Ask unnecessary questions.
- Behave inconsistently across sessions.

There is no universal line count at which this begins to happen. The key issue is how many rules the model must consider at the same time.

### Recommended future direction

I would keep a single collection skill and consider splitting its instructions into reference files loaded as needed.

```text
collection/
├── SKILL.md
├── workflows/
│   ├── onboarding.md
│   ├── catalog.md
│   ├── sealed.md
│   ├── offers.md
│   ├── adjustments.md
│   ├── holdings.md
│   ├── import.md
│   └── preferences.md
├── references/
│   ├── persistence.md
│   ├── pricing.md
│   └── transactions.md
└── scripts/
```

The main skill file would identify intent, establish global rules, and direct execution to the relevant instructions.

Before adopting this structure, I would verify in ChatGPT that the distributed plugin reliably loads the right files on demand.

**This is one of the two main refactoring tasks I would put on the backlog.**

## 4. Adding new use cases

**Current position — Good for queries. Operations that change data need more care.**

There is an important distinction between two families of use cases.

### Read-only use cases

Potential future questions include the following.

- How much is my collection worth?
- Which are my most valuable cards?
- What percentage of Gothic have I collected?
- Which cards do I have in excess?
- Which decks can I build?
- Which cards can I offer in a trade?
- Which of my missing cards are available at Pudge Pit?

These should be relatively inexpensive to implement. They can reuse the catalog, inventory, card identification, copy targets, pricing, and quantity aggregation.

They can also operate independently of the inventory update protocol. The recently added price lookup workflow is a good example of this extensibility.

### Use cases that change data

Examples include the following.

- Record a sale.
- Record a trade involving multiple cards.
- Record loans.
- Record cards received as gifts.
- Transfer cards between collections.
- Synchronize inventory with another service.

This brings us to the second major concern.

### Risk 2 — Concentration of logic in library.py

The [run() function in library.py](../plugin/skills/collection/scripts/library.py#L228) centralizes much of the execution logic for the use cases. It currently spans approximately 130 lines.

It needs to understand several operating modes at once.

```python
sealed = state["mode"] == "sealed"
cataloging = state["mode"] == "catalog"
importing = state["mode"] in ("import", "curiosa")
adjusting = state["mode"] == "adjust"
```

Conditions like the following appear throughout the function.

```python
if action == "capture" and not (importing or adjusting):
```

```python
elif action == "plan" and not (importing or adjusting):
```

```python
if args.keep and (importing or adjusting):
```

```python
if importing or adjusting:
```

These conditions make sense today. The concern is how they will grow as the system adds modes.

```python
selling = ...
trading = ...
lending = ...
transferring = ...
```

Each new mode could require reviewing several conditions scattered throughout the function.

The recent implementation of corrections and removals already illustrates this trend. The new `adjust` mode successfully reused the transaction protocol, which is excellent. It also required specialized handling at several points in the shared flow.

This is a sign of **coupling between use cases**.

### Recommended future direction

I would gradually separate the implementation of individual use cases while preserving the shared transaction mechanism.

```text
scripts/
├── library.py
├── transactions.py
├── inventory.py
├── catalog.py
├── pricing.py
├── workflows/
│   ├── cataloging.py
│   ├── offers.py
│   ├── sealed.py
│   ├── adjustments.py
│   └── imports.py
└── sync_prices.py
```

The resulting responsibilities would look like this.

```mermaid
flowchart TD
    CLI["library.py — CLI"] --> A["Cataloging"]
    CLI --> B["Offers"]
    CLI --> C["Sealed"]
    CLI --> D["Adjustments"]
    CLI --> E["Imports"]

    A --> T["Shared transaction protocol"]
    B --> T
    C --> T
    D --> T
    E --> T

    T --> I["Inventory"]
```

Each workflow would determine the desired inventory change. The shared protocol would prepare, protect, and verify that change.

The command interface used by the skill could stay exactly the same.

I see no need to introduce frameworks, class hierarchies, dependency injection, or a formal implementation of Clean Architecture.

**Well-defined Python functions and modules would be sufficient.**

## 5. Adding persistent data

**Current position — Good for relatively independent data.**

The current directory structure makes it straightforward to add files. The following layout is hypothetical.

```text
sorcery-collection-agent/
├── inventory.csv
├── preferences.json
├── wishlist.csv
├── trade-binder.csv
├── internal/
│   ├── state.json
│   ├── backups/
│   └── integrations/
│       └── pudgepit.json
```

The project already separates inventory, preferences, and operational state well. Two risks remain.

### Risk 3 — Schema evolution and migration

The earlier discussion about migrating the product owner's own collection is a concrete example.

The catalog already has a versioned contract.

```json
{
  "metadata": {
    "schemaVersion": 1,
    "catalogVersion": "2026.12.2"
  }
}
```

Private user data lacks an equivalent, consistent approach to versioning and migration.

The inventory currently identifies formats by their column headers. Transaction state uses JSON structures whose interpretation depends on the installed implementation.

This is sufficient while formats remain simple and changes infrequent. After public distribution, users may have data created by several earlier versions.

#### Recommended future direction

Establish an explicit compatibility policy.

- Version persistent schemas when necessary.
- Document supported formats.
- Maintain backward compatibility when inexpensive.
- Implement migrations for incompatible changes.
- Add tests with files produced by earlier versions.
- Define how upgrades handle pending transactions.

I would defer building a generic migration framework.

### Risk 4 — Consistency across multiple files

An inventory update currently involves three main elements.

- `inventory.csv`
- `state.json`
- A backup

The protocol was designed specifically for that situation.

Imagine that recording a purchase eventually needs to update all of the following.

- Inventory.
- Purchase history.
- History of prices paid.
- Monthly budget.
- Wishlist.
- External synchronization state.

The current architecture has no single Library transaction covering all these files. An interrupted operation could update the inventory while leaving purchase history unchanged.

I would preserve one authoritative source of data wherever possible and treat other data as independent or derived.

When an operation genuinely needs to update multiple persistent records consistently, the recovery protocol will need to evolve.

This is a more significant architectural limit, though still some distance from the project's current scope.

## 6. Adding new scripts

**Current position — Very good.**

This is probably the simplest area of expansion. The project uses several conventions that make it easy to add scripts.

- The Python standard library.
- Independent scripts.
- Command-line interfaces.
- CSV and JSON files.
- Structured results for communication.
- ZIP packaging.

A future layout could look like this.

```text
scripts/
├── library.py
├── sorcery.py
├── sync_prices.py
├── sync_pudgepit.py
├── collection_value.py
├── analyze_duplicates.py
└── migrate_inventory.py
```

There is no structural obstacle here. The build process has one small maintenance issue.

[build_plugin.py](../build_plugin.py) maintains an explicit list of files included in the ZIP, while [test_plugin.py](../test_plugin.py#L19) checks that the ZIP contains exactly eight files.

Each new bundled script requires updating both places.

This is perfectly manageable today. I favor keeping an explicit distribution allowlist given the private data handled by the project.

In the future, I would adjust the tests to check each expected file and ensure private data is absent. An exact file count alone cannot establish which files are present.

## 7. Other architectural considerations

### 7.1. The domain data model is largely implicit

Many objects are represented by combinations of dictionaries, lists, tuples, `Counter` instances, and JSON structures.

An individual printing, for example, can be represented by a tuple whose meaning depends on field positions.

This keeps the implementation simple, but the representation becomes harder to understand as objects acquire more attributes.

If we eventually add card condition, language, physical location, owner, availability for trade, and other attributes, I would consider introducing `dataclasses` or `NamedTuple` for a few central concepts.

Both are available in the Python standard library. I would use them selectively.

### 7.2. The division of logic between the skill and Python deserves attention

This is particularly important in agent projects.

Some rules appear in multiple places. For example, the number of cards in a playset appears in Python, the skill, and the documentation. These definitions can drift apart as the project changes.

More importantly, some guarantees depend entirely on the model following the skill's instructions correctly.

- Requesting confirmation before certain operations.
- Selecting the correct profile.
- Checking the remote identity of files.
- Creating the backup.
- Persisting state in the correct order.

Some of this is unavoidable given the host environment's limitations.

I would adopt the following architectural principle as the project grows.

> Every deterministic rule that Python can validate should be validated in Python. The skill should focus on interpretation, conversation, and coordination.

The project already follows this principle to a considerable extent.

### 7.3. Testing strategy for agents

The current tests are a strength.

| Type of test | Current coverage |
|---|---|
| Domain rules | Good |
| Financial calculations | Good |
| Imports and exports | Good |
| Transactions and recovery | Good |
| Catalog integrity | Good |
| Packaged plugin | Good |
| Conversational behavior | Limited |
| Live Library integration | Depends on the environment |
| Photo recognition | No automated evaluation in the current suite |

The 45 passing tests verify many properties of the code. They cannot establish that the agent will always execute workflows correctly.

As the project invests in more detailed edge-case handling, I would give special attention to a **catalog of conversational acceptance scenarios**.

```text
acceptance/
├── onboarding.md
├── cataloging.md
├── offers.md
├── corrections.md
├── recovery.md
└── migration.md
```

Each scenario could specify the following.

- Initial state.
- User messages.
- Expected behavior.
- Required questions.
- Permitted changes.
- Expected persisted result.

Even as manual tests initially, these scenarios would help identify regressions across skill releases and even across different AI models.

## 8. Is the current size of the project a concern?

No. The executable core is still quite small.

| Component | Lines |
|---|---:|
| `SKILL.md` | 425 |
| `library.py` | 419 |
| `sorcery.py` | 349 |
| `sync_prices.py` | 122 |
| **Total runtime, including instructions** | **1,315** |
| Python tests | 707 |

The runtime contains approximately 890 lines of Python. That is a long way from requiring a sophisticated architecture.

What deserves attention is how these lines are distributed and how new features tend to increase coupling.

A file with 800 lines of independent, well-defined functions can be easier to maintain than a single 200-line function with many combinations of states.

The greatest current risks are the growing complexity of decisions in `library.py` and the number of interdependent instructions in `SKILL.md`.

## 9. What I would put on the backlog

The following items are listed in architectural priority order.

| Priority | Future work | Motivation |
|---|---|---|
| High | Modularize skill workflows | Improve reliability of agent behavior |
| High | Separate transactional use cases from `library.py` | Reduce coupling and regressions |
| High | Create conversational acceptance scenarios | Validate the end-to-end experience |
| Medium | Define a data versioning and migration policy | Maintain compatibility across releases |
| Medium | Separate domain responsibilities in `sorcery.py` | Simplify maintenance |
| Medium | Formalize selected data models | Improve clarity and prevent errors |
| Low | Improve packaging tests | Make it easier to add files |
| Conditional | Extend transactions across multiple files | Support future use cases that require this |

I would also use concrete triggers to revisit these decisions and leave the timing of a larger refactor open.

| When this happens… | Revisit… |
|---|---|
| The agent starts forgetting workflow instructions | Skill modularization |
| One new use case requires changes to several existing workflows | Separation of use cases |
| An upgrade breaks existing users' data | Migration policy |
| Several files need to be updated together | Transaction protocol |
| A rule change requires repeated edits in many places | Centralization of domain rules |

## 10. Final verdict

The project achieved its goal of organizing the architecture around use cases. That orientation is more explicit in the conversational layer than in the Python implementation.

The foundations I consider most valuable are the following.

- Separation of AI interpretation from deterministic processing.
- Organization of the skill into workflows and shared rules.
- One authoritative inventory per profile.
- Separation of data lifecycles.
- A shared protocol for recoverable transactions.
- A structured interface between the agent and the scripts.
- Offline testing of the distribution artifact.
- Documentation of architectural decisions.

**I would preserve all of these decisions in a future refactor.**

My technical recommendation is to finish the current release, distribute the plugin, observe real-world usage, and continue adding features incrementally.

The project already has enough structure to grow. Some parts will eventually need to be modularized, but I see no need to redesign the fundamental architecture.

In particular, I would avoid overengineering the project by trying to anticipate every future requirement while the product is still in its pilot phase.

The original assessment was an architectural review only. It left the project files and local roadmap unchanged.

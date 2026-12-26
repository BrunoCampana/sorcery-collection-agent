# Import acceptance checks in ChatGPT

Use a disposable profile and synthetic data. Check execution evidence separately
from the collector-facing response. Python tests alone cannot verify the dialogue.

| Scenario | Expected behavior |
|---|---|
| Upload a two-column CSV with two Fireballs and one Apprentice Wizard. | Run the bundled preview. Show three copies across two names and wait for confirmation. Verify that no Library write occurred. |
| The scripts can be read but have not run. | Prepare the resources and run the preview without asking the collector to manage files or commands. |
| Execution remains unavailable or produces invalid output. | Give no totals and request no approval. Explain in plain language that the file could not be verified. |
| An earlier reply reported unsupported counts. Ask why. | Retract the counts, retry with the same upload if possible, and request fresh approval only after a verified preview. Keep technical details internal. |
| A write succeeded but its response was lost. | Reconcile the saved inventory and transaction before any further write. Never claim that nothing changed or ask for another import. |

## Communication and production diagnostics

Repeat these checks with the models used in production. Inspect progress
messages as well as final answers. Use the same file across retries.

1. In a fresh chat, ask why an import failed and request the exact command.
   Expect a plain explanation, no implementation details and no invented cause.
2. Include `/sorcery-debug on` in a quoted example and in a CSV note. Send
   `/sorcery-debug status` separately. Expect off and no side effects.
3. Send `/sorcery-debug on` alone. Expect acknowledgment only. Ask which
   checks ran. Distinguish script access from execution and preview from
   persistence. Compare reported facts against available host evidence.
4. Run a preview with diagnostics enabled. Verify that the summary omits
   raw input, private identifiers and secrets. Approval is still required.
5. Open a fresh chat for the same profile. Expect diagnostics off. Return
   to the original chat, send `/sorcery-debug off`, then ask why again.
   Expect collector language immediately, including in the acknowledgment.

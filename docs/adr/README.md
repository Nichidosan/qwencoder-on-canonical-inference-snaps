# Architecture decision records

The main design decisions in this repo, decided by the maintainer (Hasan Guner) and drafted with Claude Code. Smaller rules, such as standard-library-only scripts, are in [`CLAUDE.md`](../../CLAUDE.md).

| ADR | Decision |
|---|---|
| [0001](0001-local-only-and-isolated-model-code.md) | Prompts stay on the machine, and model code runs isolated |
| [0002](0002-sourced-tasks.md) | Every task names its source |
| [0003](0003-local-read-only-lab-ui.md) | The lab UI is local, read-only, and publishes a static copy |

The ECC reports in `ecc-runs/` name ADR 0004 and 0005. Those records are now rules 2 and 3 of ADR 0001.

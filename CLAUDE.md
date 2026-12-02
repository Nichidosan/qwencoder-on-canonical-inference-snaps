# Project rules

- Scope: tools and evals for Qwen3 Coder served by a Canonical inference snap.
- Network: scripts call only the local snap endpoint (`localhost`, default port 8340). No other hosts.
- Python scripts use the standard library only.
- Evals before code, for model behaviour: add or update tasks in `evals/` first. Script rules (such as localhost only) are covered by pytest tests.
- Tests first (pytest). Run the ECC `verification-loop` before each commit that changes code or tests, and keep its report in `ecc-runs/`. Open findings are listed in `docs/ecc-usage.md`.
- Record design decisions as ADRs in `docs/adr/`.
- Commit messages name the ECC agent or skill used (see `docs/ecc-usage.md`).
- Every results write-up in `docs/results/` shows Qwen's published scores for the model in a table next to this lab's numbers, with the source and the date it was read.

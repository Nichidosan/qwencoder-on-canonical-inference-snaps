# ADR 0001: Standard library only for scripts

**Status:** Accepted

**Context.** The scripts must run on a fresh Ubuntu machine next to the snap, including machines with no internet access (see IDEAS #1).

**Decision.** `scripts/` uses only the Python standard library (`urllib`, `json`, `subprocess`, `math`). pytest is used for tests only.

**Consequences.** No `pip install` is needed to run evals. HTTP handling is basic: no retries or streaming.

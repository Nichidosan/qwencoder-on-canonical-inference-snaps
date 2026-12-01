# Verification 2: local base URL and coverage tests

- Date: 1 Dec 2026
- ECC 2.2.3 skills: `tdd-workflow`, then `verification-loop`
- Machine: macOS (Darwin 25.3.0), Python 3.14.7, pytest 9.2.0 in a temporary virtualenv
- Scope: the `--base-url` rule in the three scripts, and coverage tests. `evals/` and `scripts/graders.py` are unchanged (compared byte for byte).

```
VERIFICATION REPORT
==================

Build:     PASS     (no build step; sources compile on 3.14.7, 3.13.5, 3.9.6)
Types:     NOT RUN  (pyright and mypy not installed)
Lint:      NOT RUN  (ruff not installed)
Tests:     PASS     (151/151 passed, 97.9% line coverage; target 80%)
Security:  FAIL     (2 open network issues, plus open graders.py review findings; 0 secrets)
Diff:      9 files changed, 3 added, plus this report (no git; compared with a copy taken before the change)

Overall:   NOT READY for PR
Target:    NOT PERFORMED (no snap on this machine; tests use a fake local server)
Next permitted step: run smoke_test.py in the Ubuntu VM with the snap up
```

## TDD evidence

Journey: as someone running these scripts on private code, I want a `--base-url` that is not on this machine to be refused before any request, so that a typo cannot send prompts elsewhere.

| Step | Command | Result |
|---|---|---|
| RED | `python -m pytest -q`, new tests with the original scripts (in a copy) | 69 failed, 82 passed. The failures are 23 rejected URLs × 3 scripts |
| GREEN | `python -m pytest -q` | 151 passed |
| Mutation check | 13 edits to the guard, one at a time, in a copy | 13 caught |

In RED, the network call was stubbed, so no test contacted another host. The first mutation run found one part of the guard (the `%` check) that no test exercised; a scoped IPv6 address was added to the tests, and all 13 were then caught. Checkpoint commits were not made: the folder is not a git repository.

RED was first recorded, before the code was written, as 66 failed and 68 passed. That run had one fewer URL and an eval task that was later removed. The numbers in the table are a rerun with the final tests.

| # | What is guaranteed | Test |
|---|---|---|
| 1 | Each script exits with code 2 for 23 non-local or ambiguous URLs, before any request or output file | `tests/test_base_url.py` |
| 2 | Each script accepts 7 local forms (`localhost`, 127.0.0.0/8, `::1`, http and https) | `tests/test_base_url.py` |
| 3 | `smoke_test.py` asks the served model, prints the answer, and stops if no model is served | `tests/test_smoke_test.py` |
| 4 | `measure_snap.py` saves its report with and without a URL, and copes with missing commands and processes | `tests/test_measure_snap.py` |
| 5 | `run_evals.py` says why a task has no score | `tests/test_run_evals.py` |

## Coverage

Measured with `sys.monitoring` (Python standard library), including the `run_evals.py` subprocess. It is not coverage.py, so the figures can differ slightly from that tool.

| File | Lines |
|---|---|
| `graders.py` | 51/53 (96%) |
| `measure_snap.py` | 92/95 (97%) |
| `run_evals.py` | 84/84 (100%) |
| `smoke_test.py` | 52/53 (98%) |
| Total | 279/285 (97.9%) |

The first run had 79.3% by statements and 77.4% by lines. Compare 77.4% with 97.9%.

## Issues to fix

1. `call()` follows a redirect to another server. Reproduced with two local servers.
2. With `http_proxy` set and no `no_proxy`, `call()` sends the prompt to the proxy, even for a `127.0.0.1` URL. Reproduced with two local servers.
3. The `graders.py` review findings from the first run are open: output that crashes the run, forged passes, loose equality, code block extraction, and grades that depend on the Python version.
4. Types and lint have not been run, so the "done" rule in `CLAUDE.md` is not fully met.
5. `measure_snap.py` needs `/proc`, so it stops with an error on macOS. The tests stub that part.

# Verification 3: model code only on Linux, under a memory limit

- Date: 1 Dec 2026
- ECC 2.2.3 skills: `tdd-workflow`, then `verification-loop`
- Machine: macOS (Darwin 25.3.0), Python 3.14.7, pytest 9.2.0 in a temporary virtualenv
- Scope: the guards for model code in `scripts/graders.py`, their option in `scripts/run_evals.py`, pytest tests and docs. `evals/` is unchanged (compared byte for byte).

```
VERIFICATION REPORT
==================

Build:     PASS     (no build step; sources compile on 3.14.7, 3.13.5, 3.9.6)
Types:     NOT RUN  (pyright and mypy not installed)
Lint:      NOT RUN  (ruff not installed)
Tests:     PASS     (180/184 passed, 4 skipped: Linux only; 97.7% line coverage; target 80%)
Security:  FAIL     (2 open network issues, plus open graders.py review findings; 0 secrets)
Diff:      8 files changed, 2 added, plus reports (no git; compared with a copy taken after change 1)

Overall:   NOT READY for PR
Target:    NOT PERFORMED (Ubuntu VM: the memory limit has not run on Linux yet)
Next permitted step: run `python3 -m pytest -q` in the Ubuntu VM; 184 passed is expected
```

## Not verified

The memory limit has not been exercised on Linux. This Mac has no Linux environment running (Multipass is not installed, and the Docker daemon is stopped), and macOS refuses a 2 GB `RLIMIT_AS`. The four skipped tests cover it:

- code that needs 512 MiB fails under a 256 MiB limit
- the same code passes under the default limit
- model code cannot raise its own limit
- `run_evals.py --allow-exec` end to end as a command

What was checked here: the child program calls `setrlimit(RLIMIT_AS, (limit, limit))` before it opens the model's code, using a stand-in for the `resource` module.

Off Linux, the tests that run the answers stored in this repo lift both guards with a fixture (`trusted_code` in `tests/conftest.py`). Before that fixture was added, the new rule refused exactly those 33 tests on this Mac.

## TDD evidence

Journey: as someone evaluating a local model, I want the code it writes to run only in the Ubuntu VM and with limited memory, so that a bad answer cannot run on my Mac or exhaust the machine.

| Step | Command | Result |
|---|---|---|
| RED | `python -m pytest -q`, before the code | 23 failed, 157 passed, 3 skipped |
| RED, repeated | `tests/test_exec_guard.py` with the change 1 scripts (in a copy) | 23 failed, 6 passed, 3 skipped |
| GREEN | `python -m pytest -q` | 180 passed, 4 skipped |
| Mutation check | 17 edits to the guards, one at a time, in a copy | 17 caught |
| On this Mac | `run_evals.py --allow-exec` | exit code 2, "model code runs only on Linux", no output folder |

During RED, one test passed for the wrong reason (an "unrecognized arguments" message contained `--memory-mb`). Its assertion was made strict, which moved RED from 20 to 23 failures.

| # | What is guaranteed | Test |
|---|---|---|
| 1 | Model code is refused on macOS, Windows, FreeBSD and Cygwin, through `grade` (code and HumanEval) and `grade_code`, and no process starts | `tests/test_exec_guard.py` |
| 2 | `--allow-exec` outside Linux exits with code 2 before any request or output file | `tests/test_exec_guard.py` |
| 3 | Grading that runs no code works on any OS | `tests/test_exec_guard.py` |
| 4 | The limit is 2 GiB by default, can be overridden, and cannot be switched off | `tests/test_exec_guard.py` |
| 5 | The child sets soft and hard limits before it reads the model's code | `tests/test_exec_guard.py` |
| 6 | `--memory-mb` reaches the grader and is recorded in `summary.json` | `tests/test_exec_guard.py` |

## Coverage

Measured with `sys.monitoring` (Python standard library), not coverage.py.

| File | Lines |
|---|---|
| `graders.py` | 63/65 (97%) |
| `measure_snap.py` | 92/95 (97%) |
| `run_evals.py` | 97/98 (99%) |
| `smoke_test.py` | 52/53 (98%) |
| Total | 304/311 (97.7%) |

## Issues to fix

1. Run the four Linux tests in the Ubuntu VM.
2. `call()` follows a redirect to another server, and uses `http_proxy` even for `127.0.0.1`. Both reproduced with local servers.
3. The `graders.py` review findings from the first run are open: output that crashes the run, forged passes, loose equality, code block extraction, and grades that depend on the Python version. Processes that a model answer starts still survive the timeout, and the child still sees the parent's environment.
4. Limits of this change (ADR 0005): "Linux" does not prove the machine is a VM, the memory limit is per process, and a process running as root can raise it.
5. Types and lint have not been run, so the "done" rule in `CLAUDE.md` is not fully met.

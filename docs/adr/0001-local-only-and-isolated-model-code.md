# ADR 0001: Prompts stay on the machine, and model code runs isolated

**Decided:** 1 Dec 2026 by Hasan Guner, the maintainer. Drafted with Claude Code. Rules 2 and 3 were added the same day after the ECC test-first sessions.

**Context.** The lab tests whether code can stay on the machine, so the scripts must not send prompts anywhere else. The code graders also run code written by the model, which must not run on the Mac itself or without limits. `RLIMIT_AS` cannot be set to 2 GB on macOS: `setrlimit` raises `ValueError` (checked on Darwin 25.3.0, Python 3.14).

**Decision.**
1. Model code runs only with `--allow-exec`, in a separate `python -I` process, in a temporary folder, with a 10-second timeout.
2. `smoke_test.py`, `run_evals.py` and `measure_snap.py` refuse a `--base-url` that is not local and exit with code 2, before any request or output file. Local means `http` or `https` with host `localhost`, an address in 127.0.0.0/8, or `::1`. URLs that parsers can read in different ways are refused: user information (`@`), percent-encoding in the host, white space and control characters.
3. Model code runs only on Linux, and the child process sets `RLIMIT_AS` before it reads the code, with equal soft and hard limits. The default is 2 GiB, changed with `--memory-mb`, and it cannot be switched off. `summary.json` records the limit, because it can change whether an answer passes. Off Linux, `run_evals.py --allow-exec` exits with code 2 before any request. Tests that run the answers stored in this repo lift both guards with a test fixture; tests of the guards do not.

**Consequences.**
- Evals with `--allow-exec` need the Ubuntu VM. A snap on another host needs a tunnel to `localhost`.
- The URL check covers the URL only: `urllib` still follows redirects and uses proxy settings from the environment, so those two routes off the machine remain open.
- This is not a full sandbox. The child process has the user's file and network rights, "Linux" does not prove the machine is a VM, the memory limit is per process, and a process running as root can raise it. Run evals in a VM with no sensitive data.

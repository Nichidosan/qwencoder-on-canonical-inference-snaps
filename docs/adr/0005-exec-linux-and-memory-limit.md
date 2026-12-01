# ADR 0005: Model code runs only on Linux, under a memory limit

**Status:** Accepted

**Context.** ADR 0002 asks people to run the code graders on a test machine or VM, but nothing stopped `--allow-exec` on the Mac itself. Model code also had no memory limit. `RLIMIT_AS` cannot be set to 2 GB on macOS: `setrlimit` raises `ValueError` (checked on Darwin 25.3.0, Python 3.14).

**Decision.**
1. `graders.py` refuses to run model code unless the OS is Linux. `run_evals.py --allow-exec` checks this first and exits with code 2, before any request or output file. Graders that run no code work on any OS.
2. The child process sets `RLIMIT_AS` before it reads the model's code, with equal soft and hard limits so that the code cannot raise them without privileges. The default is 2 GB (2 GiB), overridable with `--memory-mb` or the `memory_bytes` argument. There is no way to switch it off.
3. `summary.json` records the limit, because it can change whether an answer passes.
4. Off Linux, tests that run the answers stored in this repo lift both guards with a test fixture. Tests of the guards do not use it.

**Consequences.** Evals with `--allow-exec` need the Ubuntu VM. "Linux" does not prove that the machine is a VM. The limit applies to each process, not to all of them together, so code that starts several processes can use more. A process running as root can raise its own hard limit. The grader is still not a full sandbox (ADR 0002).

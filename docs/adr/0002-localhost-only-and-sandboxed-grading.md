# ADR 0002: Localhost only, and sandboxed code grading

**Status:** Accepted

**Context.** The lab tests whether code can stay on the machine. The code graders also run code written by the model.

**Decision.**
1. Scripts call only the base URL given on the command line, which should be the local snap (default `127.0.0.1:8340`).
2. Model code runs only with `--allow-exec`, in a separate `python -I` process, in a temporary folder, with a 10-second timeout.

**Consequences.** The grader is not a full sandbox: the child process has the user's file and network rights. Run evals on a test machine or VM, not on a machine with sensitive data.

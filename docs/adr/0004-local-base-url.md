# ADR 0004: Scripts refuse a base URL that is not local

**Status:** Accepted

**Context.** ADR 0002 says the scripts call only the base URL given on the command line, which should be the local snap. Nothing enforced it: a mistyped `--base-url` sent the prompts to whatever host it named.

**Decision.**
1. `smoke_test.py`, `run_evals.py` and `measure_snap.py` check `--base-url` while reading the arguments and exit with code 2, before any request or output file, if it is not local.
2. Local means `http` or `https`, with host `localhost`, an address in 127.0.0.0/8, or `::1`.
3. URLs that parsers can read in different ways are refused: user information (`@`), percent-encoding in the host, white space and control characters.

**Consequences.** A snap on another host needs a tunnel to `localhost`. The check covers the URL only: `urllib` still follows redirects and uses proxy settings from the environment, so those two routes off the machine remain open.

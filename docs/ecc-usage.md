# How this repo uses ECC

This repo is built with Claude Code and [ECC](https://github.com/affaan-m/ECC) (Everything Claude Code), an MIT-licensed set of agents, skills, commands, hooks and rules. This page lists the ECC parts used so far, what came out of them, and what is not used yet. Everything listed as used links to a report or a commit.

## 1. Setup

| Item | Value | Source |
|---|---|---|
| ECC version | 2.2.3 | `VERSION` file in the ECC repo |
| Install | `ecc` plugin from the `affaan-m/ECC` marketplace, added in the Claude desktop app (Settings → Plugins → Add marketplace, then Add to this computer). Applies to every local session on the Mac, not only this repo | Done 1 Dec 2026 |
| Hook profile | `standard`, ECC's default. `strict` is set with `ECC_HOOK_PROFILE=strict` and is not used yet | ECC `hooks/README.md` |
| Project rules | [`CLAUDE.md`](../CLAUDE.md). ECC `rules/common` and `rules/python` are not copied in yet | ECC README |

## 2. Workflow: one change, end to end

Each change is meant to go through these six steps. The last column says which steps have been used on this repo so far.

| Step | ECC part | What it produces here | Used so far |
|---|---|---|---|
| 1. Look before building | `search-first` skill | Check for an existing client or eval tool before writing one | Not yet |
| 2. Decision record | `architecture-decision-records` skill | ADRs in [`docs/adr/`](adr/) | Rules 2 and 3 of ADR 0001 came out of the step 4 sessions |
| 3. Evals before code | `eval-harness` skill | The standards pack (6 tasks) and the HumanEval subset (20 problems) in `evals/`, graded by code, tracked as pass@k and pass^k | The packs were written before ECC was installed |
| 4. Tests first | `tdd-workflow` skill | Failing pytest tests, then the smallest change to pass them, then deliberate breaks to check the tests | Yes, twice (section 4) |
| 5. Review | `python-reviewer` and `security-reviewer` agents | Review notes | Not yet |
| 6. Verify | `verification-loop` skill | Build, types, lint, tests with coverage, security and diff, with a PASS/FAIL report | Yes, three times (section 4) |

## 3. Hooks

The plugin's hooks run in every local session. These four run in the `standard` profile and matter most for this repo: `pre:config-protection` (guards config files), `pre:governance-capture` (records what the agent did), `stop:format-typecheck` (format and type checks at the end of a turn) and `stop:cost-tracker` (cost per session). No project-specific hook is written yet.

## 4. Evidence log

"Committed" means a local commit in this repo. Nothing is pushed until the repo is published.

| Date | Step | ECC part | Result | Commit |
|---|---|---|---|---|
| 1 Dec 2026 | Setup | `ecc` plugin | `/ecc:` commands listed in new local sessions of the Claude desktop app | None: no repo change |
| 1 Dec 2026 | 6. Verify | `verification-loop` skill | NOT READY: 46/46 tests pass, coverage about 79% (target 80%), security FAIL (network calls and grader findings, 0 secrets); types, lint and diff not run because the tools were missing | None: report only, before the fixes below |
| 1 Dec 2026 | 4. Tests first, then 6. Verify | `tdd-workflow`, `verification-loop` | Scripts refuse a non-local `--base-url` ([ADR 0001](adr/0001-local-only-and-isolated-model-code.md)). RED 69 failed, GREEN 151 passed, 13 of 13 deliberate breaks caught, coverage 77% to 98%. Verify: tests PASS, security still FAIL on open items. Report: [`ecc-runs/2026-12-01-verification-2.md`](../ecc-runs/2026-12-01-verification-2.md) | `ac17976`, together with the next row |
| 1 Dec 2026 | 4. Tests first, then 6. Verify | `tdd-workflow`, `verification-loop` | Model code only on Linux, under a 2 GB memory limit ([ADR 0001](adr/0001-local-only-and-isolated-model-code.md)). RED 23 failed, GREEN 180 passed and 4 skipped on macOS, 184 passed on Linux, 17 of 17 deliberate breaks caught. Verify: tests PASS, security still FAIL on open items. Report: [`ecc-runs/2026-12-01-verification-3.md`](../ecc-runs/2026-12-01-verification-3.md) | `ac17976` |
| 2 Dec 2026 | 4. Tests first, then 6. Verify | `tdd-workflow`, `verification-loop` | Lab UI: `scripts/lab_ui.py` and `ui/`, live run files from `run_evals.py` ([ADR 0003](adr/0003-local-read-only-lab-ui.md)). RED 31 failed and 8 errors, GREEN 226 passed in the VM, 12 of 12 deliberate breaks caught after two tests were tightened, `lab_ui.py` 94% of lines. Verify: tests and security PASS for this change, types and lint not run. Report: [`ecc-runs/2026-12-02-verification-4.md`](../ecc-runs/2026-12-02-verification-4.md) | `12ef866` |
| 2 Dec 2026 | 4. Tests first, then 6. Verify | `tdd-workflow`, `verification-loop` | Failed or slow requests count as failed answers; repair round, sampling options and spec pack for a second pass ([ADR 0004](adr/0004-second-pass-repair-and-spec-prompts.md)). 247 passed in the VM, 13 of 13 deliberate breaks caught. Report: [`ecc-runs/2026-12-02-verification-5.md`](../ecc-runs/2026-12-02-verification-5.md) | this commit |

Both changes were committed with the verify result still NOT READY, because the remaining security items were open before these changes and are tracked rather than hidden. They are:

1. HTTP redirects and proxy settings: `urllib` follows redirects and uses proxy settings from the environment, so a local `--base-url` can still lead off the machine ([ADR 0001](adr/0001-local-only-and-isolated-model-code.md)).
2. Grader review findings: output that crashes the run, forged passes, loose equality, code block extraction, grades that depend on the Python version, processes that outlive the timeout, and the child process seeing the parent's environment.

## 5. Not used yet

- Copying ECC `rules/common` and `rules/python` into `.claude/rules/ecc/`, and the `strict` hook profile.
- The review agents (step 5), and `/security-scan` on the agent setup.
- ECC in Qwen Code on the local model: see the "Two harnesses" idea in [`IDEAS.md`](../IDEAS.md).

## Commit convention

Commit messages name the ECC part behind the change, for example `fix: … (ECC tdd-workflow)`.

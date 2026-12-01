# How this repo uses ECC

This repo is built with Claude Code and [ECC](https://github.com/affaan-m/ECC) (Everything Claude Code), an MIT-licensed harness of agents, skills, commands, hooks and rules. This page lists which ECC parts are used, why, and the commits that came out of them.

> **Status: plan.** Sections marked `TODO` are filled in from real sessions only. Nothing on this page is claimed as done until it links to a commit.

## 1. Setup

| Item | Value | Source |
|---|---|---|
| ECC version | 2.2.3 (README at install time; confirm in the plugin page) | `VERSION` file in the ECC repo |
| Install | `ecc` plugin from the `affaan-m/ECC` marketplace, added in the Claude desktop app (Settings → Plugins → Add marketplace, then Add to this computer). Applies to every local session on the Mac, not only this repo | Done 1 Dec 2026 |
| Hook profile | `strict` (ECC hooks are tagged `minimal`, `standard` or `strict`) | `hooks/hooks.json`, `hooks/README.md` |
| Project rules | [`CLAUDE.md`](../CLAUDE.md), plus ECC `rules/common` and `rules/python` | ECC `rules/` |
| Config committed | `.claude/` | TODO |

## 2. Workflow: one change, end to end

Each change goes through the same six steps. The ECC part for each step is in brackets.

| Step | ECC part | What it produces here |
|---|---|---|
| 1. Look before building | `search-first` skill | Check for an existing client or eval tool before writing one |
| 2. Impact and decision | `change-impact` skill, `architecture-decision-records` skill | Impact note before the change; ADRs in [`docs/adr/`](adr/) (0001 and 0002 written so far) |
| 3. Evals before code | `eval-harness` skill | The standards pack (6 tasks) and the HumanEval subset (20 problems) in `evals/`, graded by code, tracked as pass@k and pass^k |
| 4. Tests first | `tdd-workflow` / `python-testing` skills, `tdd-guide` agent | Failing pytest tests, then the smallest change to pass them |
| 5. Review | `python-reviewer` and `security-reviewer` agents | Review notes; the security check confirms that no code calls anything but localhost |
| 6. Verify and checkpoint | `verification-loop` skill, `/checkpoint` command | Build, lint, tests with coverage, security grep and a diff review, with a PASS/FAIL report |

If a Java service is added later, steps 4 and 6 switch to the `quarkus-tdd` and `quarkus-verification` skills.

## 3. Guardrails (hooks)

These ECC hooks run in the `strict` profile and matter most for this repo:

| Hook | When it runs | Why it matters here |
|---|---|---|
| `pre:config-protection` | Before edits | Protects config files from unplanned changes |
| `pre:governance-capture` | Before shell commands and edits | Keeps a record of what the agent did |
| `stop:format-typecheck` | End of each turn | Format and type checks before work is called done |
| `stop:cost-tracker` | End of each turn | Cost per session, for the local vs cloud comparison |
| `stop:evaluate-session` | End of each turn | Feeds the learning loop in section 5 |

**Planned project rule:** a `/hookify` rule that blocks any new network call to a host other than `localhost` in `scripts/`. TODO: rule file and commit.

## 4. Security of the agent setup

- `/security-scan` (AgentShield) on `.claude/`, `CLAUDE.md`, hooks and MCP config before each release. TODO: first report.
- `/harness-audit` for a repo readiness scorecard. TODO: first score, and the score after fixes.

## 5. Learning loop

- `continuous-learning-v2` keeps project-scoped "instincts" from each session.
- `/learn-eval` saves a pattern only after a quality check.
- `/skill-create` turns this repo's git history into a skill. The target is an **`inference-snap-ops`** skill: install, `status`, `use-engine`, port and engine checks. That skill is what a future ECC fork would add.

## 6. Same rulebook, two harnesses

| Harness | Model | How ECC is loaded |
|---|---|---|
| Claude Code | Cloud Claude model | `ecc@ecc` plugin |
| Qwen Code CLI | Qwen3 Coder from the local snap (default port 8340) | `qwen extensions install https://github.com/affaan-m/ECC:ecc` |

**Test:** run the same eval pack through both and compare pass@k, time and cost.

**Known limits** (from ECC's own Qwen guide): the Qwen adapter is experimental, the extension reports rule warnings, and hook compatibility is not established. Results will state this. TODO: confirm that Qwen Code connects to the snap's OpenAI-compatible endpoint.

## 7. Evidence log

| Date | Step | ECC part | Result | Commit |
|---|---|---|---|---|
| 1 Dec 2026 | Setup | `ecc` plugin | `/ecc:` commands listed in new local sessions of the Claude desktop app | none (no repo change) |
| 1 Dec 2026 | 6. Verify | `verification-loop` skill | NOT READY: build PASS; 46/46 tests pass but coverage about 79% (target 80%); security FAIL (3 network findings, graders.py findings, 0 secrets); types, lint and diff not run (pyright, ruff, git missing) | none (report only) |
| 1 Dec 2026 | 4. Tests first | `tdd-workflow` skill | Scripts refuse a non-local `--base-url` (ADR 0004). RED 69 failed, GREEN 151 passed, 13 of 13 mutations caught, coverage 77% to 98%. Found two open gaps: redirects and proxy settings | not yet (report `ecc-runs/2026-12-01-verification-2.md`) |
| 1 Dec 2026 | 4. Tests first | `tdd-workflow` skill | Model code only on Linux, 2 GB memory limit (ADR 0005). RED 23 failed, GREEN 180 passed and 4 skipped on macOS; 184 passed on Linux; 17 of 17 mutations caught | not yet (report `ecc-runs/2026-12-01-verification-3.md`) |
| TODO | | | | |

## Commit convention

Commit messages name the ECC part behind the change, for example `test: eval runner (ECC tdd-workflow)` or `fix: review findings (ECC python-reviewer)`.

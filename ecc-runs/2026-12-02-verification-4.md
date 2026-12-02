# Verification 4: lab UI and live run files

- Date: 2 Dec 2026
- ECC 2.2.3 skills: `tdd-workflow`, then `verification-loop`
- Machines: tests in the Ubuntu 26.04 VM (`qwen`, Multipass, Python 3.14.4, pytest from `python3-pytest`); page checked in a browser on macOS (Darwin 25.3.0, Python 3.14.7) against synthetic results in a scratch folder
- Scope: new `scripts/lab_ui.py`, `ui/index.html`, `ui/app.css`, `ui/app.js`, `tests/test_lab_ui.py`; `run_evals.py` writes `run.json`, flushes each answer and records `started` and `finished`; ADR 0003; README, ADR index and Mac guide. `evals/` is unchanged.

```
VERIFICATION REPORT
==================

Build:     PASS     (py_compile on 3.14.7 and 3.14.4; node --check ui/app.js on Node 26.13)
Types:     NOT RUN  (pyright and mypy not installed on the Mac or in the VM)
Lint:      NOT RUN  (ruff not installed)
Tests:     PASS     (226/226 in the VM; lab_ui.py 94.1% and run_evals.py 93.5% of lines, trace module; target 80%)
Security:  PASS for this change (0 secrets; no new network calls; no HTML from model output)
           Open items from earlier reports are unchanged (see Issues to fix)
Diff:      6 files changed, 7 added

Overall:   NOT READY for PR (types and lint not run; earlier security items open)
Target:    NOT PERFORMED (no eval has run on the snap: the server is OOM-killed while loading, see below)
Next permitted step: decide how to cap the snap's context size; then run_evals.py in the VM with lab_ui.py open on the Mac
```

## TDD evidence

Journeys:
1. As the person running a long CPU eval, I want answers done of planned, pass and fail per task as they arrive, and the time left, so I can follow the run live.
2. As a reader of the published lab, I want a static page of finished runs that shows the model's answers safely, without a server.
3. As the maintainer, I want the UI server to stay on this machine and read-only: loopback only, and only result files reached through validated run ids.

| Step | Command (in the VM, `~/lab`) | Result |
|---|---|---|
| RED | `python3 -m pytest -q tests/test_lab_ui.py tests/test_run_evals.py`, with an empty `lab_ui.py` stub | 31 failed, 8 errors (server fixture), 2 passed (the two existing summary tests) |
| GREEN | same | 41 passed |
| GREEN, full suite | `python3 -m pytest -q` | 221 passed |
| Mutation check | 12 deliberate breaks, one at a time, in a copy at `/tmp/mut` | 10 caught, 2 missed |
| Tests tightened | the two weak tests below | |
| Mutation check, again | same 12 breaks | 12 caught |
| Final | `python3 -m pytest -q` | 226 passed |

The two misses:
- Removing the run-id check went unseen because the test ids (`..`, `../etc`) pointed at folders without run files, which were refused anyway. The test now places a run-like folder, and a folder with a valid run id, outside `results/` and checks that neither can be reached.
- Removing the explicit `POST` handler went unseen because Python's default answer to an unknown method is 501, which the test accepted. The test now requires 405 for `POST`, `PUT`, `PATCH` and `DELETE`.

Breaks caught: JSON not escaped in the export; any `--host` accepted; run-id check removed; `POST` handler removed; unfinished runs exported; a run never shown as stopped; time left ignoring the answers still to go; a partial last line breaking the read; pending cells missing; no flush per answer; plan not written; `started` missing from the summary.

| # | What is guaranteed | Test |
|---|---|---|
| 1 | `run.json` (plan, settings, task list, planned answers) exists before the first request | `test_plan_and_answers_are_on_disk_while_the_run_goes` |
| 2 | Each answer is on disk before the next request | same |
| 3 | `summary.json` keeps its fields and adds `started` and `finished` | `check_results` in `tests/test_run_evals.py` |
| 4 | Progress counts done of planned, pass, fail and not graded, a cell per task and answer, and time left from the median answer time | `test_progress_*` |
| 5 | A line still being written is skipped without an error | `test_read_jsonl_*` |
| 6 | A run is done (summary), running (written in the last 15 minutes) or stopped | `test_run_status` |
| 7 | Only folders named `YYYYMMDD-HHMMSS` inside `results/` can be read | `test_load_run_refuses_anything_but_a_run_id`, `test_server_answers_404_outside_its_files` |
| 8 | The server answers `GET` only (405 for writes) and serves only the page, its two files and the API | `test_server_*` |
| 9 | `--host` must be a loopback address; anything else exits with code 2 | `test_cli_refuses_a_host_that_is_not_loopback` |
| 10 | The export is one file, includes finished runs only, and an answer containing `</script>` cannot leave its data block but reads back intact | `test_export_*` |

## Checked by hand in a browser

With synthetic results (a finished run, a snap measurement, and a run that gained one answer every 2 seconds): the live view (progress bar, timer, "working on" line, cells filling in), the answer view with grader cases, an answer containing `</script><b>…` shown as text, the finished view with pass@1, pass@3 and pass^3, the snap panel, dark mode, a 375-pixel phone width, and the export served as a static file with no further requests. Two layout fixes came out of it (column widths across packs, the phone header).

## Security

- Secrets: no matches for key or password patterns in `scripts/`, `ui/` or `tests/`.
- Network: `lab_ui.py` makes no outbound calls. `app.js` calls only `fetch` on the relative `api/` paths of the page's own server, and the page loads no fonts, scripts or styles from other hosts.
- HTML: `app.js` has no `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` or `eval`; model output is set with `textContent`.

## Not verified

- No eval has run on the snap. In the 26 GB VM the snap's `cpu` engine (rev 63) is OOM-killed while loading: the server starts with `--fit-ctx 4096` and no upper bound, llama.cpp sizes the context to 260,096 tokens with 4 slots ("projected to use 25135 MiB of host memory vs. 25981 MiB"), and systemd records `oom-kill` with a 24.8 GB peak, three times between 10:23 and 10:41. Listed in the README's known gaps.
- The serve loop in `main()` is not covered by tests; it was run by hand.
- Types and lint, as in the earlier reports.

## Issues to fix

1. Cap the snap's context size (maintainer's decision), then run the evals with the UI open.
2. Earlier items unchanged: `call()` follows redirects and uses proxy settings; the `graders.py` review findings.
3. Types and lint have not been run.

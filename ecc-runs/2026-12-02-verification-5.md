# Verification 5: failed requests, repair round, sampling options, spec pack

- Date: 2 Dec 2026
- ECC 2.2.3 skills: `tdd-workflow`, then `verification-loop`
- Machines: tests in the Ubuntu 26.04 VM (`qwen`, Python 3.14.4, pytest from `python3-pytest`); lab UI checked in a browser on macOS against the first pass and a stopped second-pass run
- Scope: `scripts/run_evals.py` (failed or slow requests, `--max-tokens`, `--request-timeout`, `--repair`, `--top-p`, `--top-k`, `--repeat-penalty`), `evals/standards_spec_tasks.jsonl`, `ui/app.js` and `ui/app.css` (repair view), tests, ADR 0004. `evals/standards_tasks.jsonl` and `evals/humaneval_subset.jsonl` are unchanged.

```
VERIFICATION REPORT
==================

Build:     PASS     (py_compile in the VM; node --check ui/app.js)
Types:     NOT RUN  (pyright and mypy not installed)
Lint:      NOT RUN  (ruff not installed)
Tests:     PASS     (247/247 in the VM; run_evals.py 95.2%, lab_ui.py 94.1% of lines, trace module)
Security:  PASS for this change (0 secrets; no HTML from model output; no new hosts)
           Open items from earlier reports are unchanged
Diff:      10 files changed, 5 added

Overall:   NOT READY for PR (types and lint not run; earlier security items open)
Target:    VERIFIED for the timeout fix (first pass: 130/130 answers, 0 failed requests, on the snap);
           the repair round ran on 3 answers before the second pass was stopped
Next permitted step: run the second pass when the maintainer decides
```

## TDD evidence

| Change | RED | GREEN | Deliberate breaks |
|---|---|---|---|
| A slow or failed request counts as a failed answer; `--max-tokens`, `--request-timeout` | 5 failed (one test first passed for the wrong reason, "unrecognized arguments"; made strict) | 231 passed | 6 of 6 caught |
| Repair round, sampling options, `feedback()`, spec pack | collection errors: `feedback` missing, spec pack missing | 247 passed | 7 of 7 caught |

While writing the first change, the error handler also caught `TypeError`, which hid a test stub with the wrong signature as a failed answer. It was narrowed to network, timeout and response-shape errors.

| # | What is guaranteed | Test |
|---|---|---|
| 1 | A timed-out or failed request is recorded as a failed answer with its reason, and the run reaches `summary.json` | `test_a_slow_or_failed_answer_is_recorded_and_the_run_goes_on` |
| 2 | `max_tokens` and the timeout are sent and recorded; zero or negative values exit with code 2 | `test_answer_length_and_timeout_are_sent_and_recorded`, `test_limits_must_be_positive` |
| 3 | A repair round sends the model's answer back with exactly one failing case, grades the new answer, keeps the first try, and reports `first_pass@1` | `test_a_repair_round_shows_one_failing_case_and_grades_the_new_answer` |
| 4 | Without `--repair`, every request has one message | `test_no_repair_unless_asked` |
| 5 | Sampling settings are sent only when given, and recorded | `test_sampling_settings_are_sent_and_recorded`, `test_unset_sampling_settings_are_left_to_the_server` |
| 6 | Feedback names the first failing case, an expected error, a missing code block, a timeout or a HumanEval failure | `test_feedback_*` |
| 7 | The spec pack keeps the original graders and test cases, gives no test input away, and the reference answers pass it | `test_spec_pack_keeps_the_tasks_and_test_cases`, `test_reference_answers_pass_the_spec_pack` |

## Not verified

- The second pass has not run (stopped by the maintainer after 3 answers).
- The repair view in the lab UI was checked by hand only.
- Types and lint, as in the earlier reports.

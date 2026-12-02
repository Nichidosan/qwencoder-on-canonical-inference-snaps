# First pass on the snap: 2 Dec 2026

Qwen3-Coder-30B-A3B in Canonical's `qwen3-coder` snap, on the CPU of an Ubuntu VM, passed all 100 HumanEval 0–19 answers and 15 of 30 answers on the payment-standards pack. Three of the six standards tasks passed every time; the other three failed every time, each with one wrong detail in otherwise sound code.

Data: [`2026-12-02-first-pass/`](2026-12-02-first-pass/) holds `run.json` (plan and settings), `summary.json` (scores), `answers.jsonl` (all 130 answers with their grader results) and `snap_metrics.json`.

## Setup

| Item | Value |
|---|---|
| Model | Qwen3-Coder-30B-A3B-Instruct, Q4_K_M (the snap's only quantisation): 30.5B parameters, 3.3B active per token |
| Snap | `qwen3-coder` 2.0.0-beta.14+7e755bd, revision 63, `cpu` engine (llama.cpp 9611) |
| Machine | Multipass 1.17.2 VM (QEMU) on an Apple M3 Pro Mac with 36 GB: Ubuntu 26.04.1, 8 vCPUs, 26 GB memory, no GPU |
| Context | Capped at 32,768 tokens: `sudo qwen3-coder set env.llama-arg-ctx-size=32768`. Without the cap the server is killed for lack of memory while loading (see [Known gaps](../../README.md#known-gaps)) |
| Eval settings | 5 answers per task, k = 3, temperature 0.2, other sampling at the server's defaults, at most 2,048 tokens and 600 s per answer, one attempt per answer, code graded in the VM under a 2 GB memory limit |
| Prompts | One short instruction per task, no examples ([`standards_tasks.jsonl`](../../evals/standards_tasks.jsonl), [`humaneval_subset.jsonl`](../../evals/humaneval_subset.jsonl)) |

## Machine cost

| Measure | Value |
|---|---|
| Install (`time sudo snap install qwen3-coder`) | 30 min 23 s for 18.5 GB |
| Model load, with the 32k cap | 3 min 47 s |
| Disk (`/snap/qwen3-coder`) | 18.6 GB |
| Server resident memory | 21.9 GB, with 4.5 GB of the VM's 25.4 GB left |
| Speed, 5 short requests (`measure_snap.py`) | 22.1 completion tokens/s median |
| Speed in the eval run | 17.0 tokens/s median, 9.5 s median answer; the run took 24 min 15 s |
| Memory pressure during the run | Mac: normal throughout, at least 37% free, 10.6 to 13.2 GB swap. VM: at least 2 GB available, Linux memory pressure 0 |

`snap_metrics.json` is stamped 14:55: the VM clock was 69 minutes slow after the Mac had slept. It was measured at 16:04.

## Results

| Task | Passed | pass@1 | pass@3 | pass^3 |
|---|---|---|---|---|
| `luhn_valid` (ISO/IEC 7812-1) | 5 of 5 | 1.00 | 1.00 | 1.00 |
| `is_valid_bic` (ISO 9362) | 5 of 5 | 1.00 | 1.00 | 1.00 |
| `to_minor_units` (ISO 4217) | 5 of 5 | 1.00 | 1.00 | 1.00 |
| `is_valid_iban` (ISO 13616) | 0 of 5 | 0.00 | 0.00 | 0.00 |
| `is_valid_rf` (ISO 11649) | 0 of 5 | 0.00 | 0.00 | 0.00 |
| `accrued_interest` (COBOL to `Decimal`) | 0 of 5 | 0.00 | 0.00 | 0.00 |
| **Standards pack** | **15 of 30** | **0.50** | 0.50 | 0.50 |
| **HumanEval 0–19** (20 tasks) | **100 of 100** | **1.00** | 1.00 | 1.00 |

No request failed, and no answer reached the 2,048-token limit (the longest was 452 tokens).

## The three failures

Each answer was checked by running it against cases with published expected values; for each failure the expected and returned values were compared, which confirms that the errors are in the answers.

1. **IBAN, 0 of 5.** All five answers add a check that characters 3 and 4 are letters. They are the check digits, so every valid IBAN is rejected before the MOD 97-10 check runs, including the SWIFT registry examples. The rest of the code (spaces removed, first four characters moved to the end, letters to numbers, mod 97 = 1) is right; `iban[2:4].isdigit()` in place of `.isalpha()` makes it pass all 6 cases.
2. **RF creditor reference, 0 of 5.** ISO 11649 uses the IBAN rule: move "RF" and the check digits to the end, then letters to numbers (R=27, F=15). Four answers already had a correct letters-to-numbers loop but hard-coded their own value for "RF" instead (`1827` twice, `1111`, `1822`); the fifth used "RF00" with a check-digit formula. Moving the first four characters and letting the loop convert them passes all 5 cases.
3. **COBOL interest, 0 of 5.** `WS-BALANCE * WS-RATE / 36500 * WS-DAYS`: 36,500 is 365 × 100, so it already turns the percent into a fraction. All five answers also divide the rate by 100, so every result is 100 times too small (10.00 instead of 1000.00). The rounding, half up as in COBOL, is right.

The pattern is the same in all three: the model knows the shape of the algorithm and gets one detail wrong from habit, in code that reads as correct. Tests with published values catch it; a quick review may not.

## Published scores next to this pass

Qwen's scores come from the chart on [its model card](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct): Qwen's own runs, with the model working as an agent that runs code or calls tools and sees the results. The lab's row is this pass: the 4-bit build on CPU, one attempt per answer, no feedback. Read from the card on 2 Dec 2026. Every results page repeats this table with its own row added.

| Benchmark | What it tests | Qwen3-Coder-30B-A3B (this model) | Qwen3-Coder-480B-A35B |
|---|---|---|---|
| SWE-bench Verified | Fixing real GitHub issues (OpenHands, 500 turns) | 51.6 | 69.6 |
| SWE-bench Verified | Same, 100 turns | 51.6 | 67.0 |
| SWE-bench Live | Fixing recent GitHub issues | 20.7 | 26.3 |
| SWE-bench Multilingual | Fixing GitHub issues in several languages | 34.7 | 54.7 |
| Multi-SWE-bench mini | Fixing GitHub issues in several languages | 19.5 | 25.8 |
| Multi-SWE-bench flash | Fixing GitHub issues in several languages | 19.3 | 27.0 |
| Terminal-Bench | Tasks in a terminal | 31.3 | 37.5 |
| Aider-Polyglot | Coding exercises in 6 languages | 33.3 | 61.8 |
| Spider2 | SQL on real databases | 21.4 | 31.1 |
| WebArena | Tasks in a web browser | 43.5 | 49.9 |
| Mind2Web | Tasks on real websites | 51.0 | 55.8 |
| BFCL-v3 | Function calling | 62.2 | 68.7 |
| TAU-Bench Retail | Tool use in a retail support task | 68.7 | 77.5 |
| TAU-Bench Airline | Tool use in an airline support task | 48.0 | 60.0 |
| **This lab, first pass (2 Dec 2026)** | Payment standards, 6 tasks | **50.0** pass@1 | Not run |
| **This lab, first pass (2 Dec 2026)** | HumanEval 0–19 | **100.0** pass@1 | Not run |

## How to read this

- This is one setup: the 4-bit build, CPU only, short prompts without examples, temperature 0.2, one attempt. Qwen recommends temperature 0.7, top_p 0.8, top_k 20 and repetition penalty 1.05 for this model; those were not used here.
- HumanEval 0–19 has been public since 2021, so a perfect score may partly reflect training data. Twenty problems are not comparable with full HumanEval results.
- Five answers per task at temperature 0.2 are nearly identical, so one mistake repeats five times; pass@3 cannot rise above pass@1 that way.

## Next

A second pass is planned with the same tasks and test cases: Qwen's recommended sampling, one repair round in which the model sees one failing case ([ADR 0004](../adr/0004-second-pass-repair-and-spec-prompts.md)), and a pack whose prompts state the rule with one worked example (`evals/standards_spec_tasks.jsonl`). Later comparisons are listed in [IDEAS.md](../../IDEAS.md).

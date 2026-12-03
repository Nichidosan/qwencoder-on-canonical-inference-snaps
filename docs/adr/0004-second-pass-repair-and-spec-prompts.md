# ADR 0004: A second pass measures repair and spec prompts, next to the unchanged first pass

**Decided:** 2 Dec 2026 by Hasan Guner, the maintainer. Drafted with Claude Code. Status: run on 2–3 Dec 2026, [results](../results/2026-12-03-second-pass.md).

**Context.** The first run on the snap (2 Dec 2026) passed all 100 HumanEval 0–19 answers and 15 of 30 standards answers: three tasks failed in every answer with the same kind of slip. That run asked once per answer, with short prompts, temperature 0.2 and the server's other sampling defaults. Qwen's model card recommends temperature 0.7, top_p 0.8, top_k 20 and repetition penalty 1.05, and Qwen reports agentic scores, where the model sees errors and tries again. A fair picture needs both the single-shot baseline and what it takes to get the tasks right.

**Decision.**
1. The first pass stays as it is and is published as the baseline. Its prompts and test cases are not changed.
2. `run_evals.py --repair N`: after a failed answer, the model gets its own answer back plus one sentence naming the first failing case (input, what it returned, what was expected) and tries again, up to N times. Only one case is shown, so the model cannot hard-code every expected value. Each answer keeps its first try (`first`), the number of attempts, and the summary has `first_pass@1` beside `pass@1`.
3. `--top-p`, `--top-k` and `--repeat-penalty` send Qwen's recommended sampling; unset, the server's defaults apply. All settings are written to `run.json` and `summary.json`.
4. `evals/standards_spec_tasks.jsonl` holds the same six tasks with the same graders and test cases. Each prompt states the rule and gives one worked example that is not a test case (checked by a test).
5. Results always name the settings: prompts (original or spec), sampling, repair rounds.

**Consequences.**
- "Pass after one repair" measures a model in a feedback loop, as coding agents use it; it is not comparable with single-shot scores, and the two are reported side by side.
- A spec prompt measures how well the model follows a written rule; the original pack measures what it knows of the standard. Both packs are kept.
- A repair round costs one more request per failed answer.

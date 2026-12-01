# ADR 0002: Every task names its source

**Decided:** 1 Dec 2026 by Hasan Guner, the maintainer. Drafted with Claude Code.

**Context.** The first task pack had seven tasks, and five of them were written for the lab without a published source. Results on such tasks say little to a reader who cannot check where the tasks came from.

**Decision.**
1. Each task in `evals/standards_tasks.jsonl` has a `source` field. Test data comes from the cited standard's published examples, or follows directly from its published rule.
2. At most one task is illustrative. It is labelled as written for this lab, and it is graded by code.
3. A fixed subset of a public benchmark (HumanEval/0 to HumanEval/19, MIT) runs alongside, as a reference point.

**Consequences.** The standards pack is small (6 tasks). Growing it means finding standards that publish examples (see the bigger standards pack idea in [IDEAS.md](../../IDEAS.md)). Rule and human graders stay in `graders.py` but no current task uses them.

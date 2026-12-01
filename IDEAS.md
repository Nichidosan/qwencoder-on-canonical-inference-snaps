# Ideas: Canonical inference snaps

Scored with RICE: Reach (1 to 10), Impact (1 to 3), Confidence (%), Effort (weeks). Score = R × I × C ÷ E. All scores are my estimates.

| # | Idea | Notes | R | I | C | E | Score |
|---|---|---|---|---|---|---|---|
| 1 | **Offline install.** Mirror the snap through Canonical's Enterprise Store (the renamed Snap Store Proxy, part of Ubuntu Pro since July 2026, with an offline mode) and install it on a machine with no internet access. | Covers install, updates and version pinning without a direct internet connection. Only the model host is offline: development with Claude Code and ECC still needs internet. Ubuntu Pro is free for personal use on up to 5 machines | 8 | 3 | 70% | 2 | 8.4 |
| 2 | **Bigger standards pack.** Add tasks from further published standards that ship examples or schemas (for example ISO 20022 messages), and run the same packs on a cloud model for comparison. | Uses the existing graders and pass@k reporting | 6 | 3 | 80% | 2 | 7.2 |
| 3 | **Quantisation comparison.** Sideload other GGUF quantisations of the same model (Q5_K_M, Unsloth's dynamic UD-Q4_K_XL and UD-Q5_K_XL, IQ4_XS) into the snap's `cpu` engine and run the same packs: pass@1, tokens per second, memory. | Uses the snap's documented sideload (`env.model-file`). On a 36 GB Mac the VM can hold files up to about 22 GB; Q8_0 (32.5 GB) does not fit | 5 | 2 | 70% | 1 | 7.0 |
| 4 | **Two harnesses, one rulebook.** ECC loaded in Claude Code (cloud) and in Qwen Code CLI (local snap), same eval pack. | ECC's Qwen adapter is marked experimental | 5 | 2 | 50% | 1 | 5.0 |
| 5 | **PL/SQL explainer.** Generate plain-English docs and a dependency list for legacy PL/SQL packages. | Based on impact analysis work in core banking | 7 | 2 | 60% | 2 | 4.2 |
| 6 | **Code Q&A with embeddings.** Pair the Nomic Embed Text snap (port 8348) with Qwen3 Coder to answer questions about a codebase. | Both run locally | 6 | 2 | 60% | 2 | 3.6 |
| 7 | **Shared team server.** Set `http.host=0.0.0.0` behind a reverse proxy with authentication, for several users. | The snap listens on 127.0.0.1 only by default | 4 | 2 | 50% | 3 | 1.3 |

Next: 1, 2 and 3.

## Background for idea 3

Published tests found small accuracy losses from quantisation. Over 500,000 evaluations of Llama 3.1 (8B, 70B, 405B) found 99.9% recovery for 8-bit and 98.9% for 4-bit on coding tasks ([Kurtic et al., arXiv:2411.02355](https://arxiv.org/abs/2411.02355)). LLM.int8() ran models up to 175B parameters in 8-bit without performance degradation ([Dettmers et al., NeurIPS 2022](https://arxiv.org/abs/2208.07339)). Those tests used FP8, INT8 and GPTQ-style INT4 formats. Idea 3 checks whether the GGUF K-quants used by llama.cpp behave the same on this lab's tasks.

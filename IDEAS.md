# Ideas: Canonical inference snaps

Ideas only: none of these is built yet, and the guides in this repo do not depend on them. The setup guide installs the snap online from the Snap Store.

Scored with RICE. Score = R × I × C ÷ E. All scores are my estimates.

- **Reach (1 to 10):** how many people could use the result. 1 = only me, 5 = one team running a local model, 8 or more = several teams or organisations.
- **Impact (1 to 3):** how much it changes their work.
- **Confidence (%):** how sure I am of reach and impact.
- **Effort:** weeks of my own time.

| Rank | Idea | Notes | R | I | C | E | Score | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | **Offline install.** Mirror the snap through Canonical's Enterprise Store (the renamed Snap Store Proxy, part of Ubuntu Pro since July 2026, with an offline mode) and install it on a machine with no internet access. | Covers install, updates and version pinning without a direct internet connection. Only the model host is offline: development with Claude Code and ECC still needs internet. Ubuntu Pro is free for personal use on up to 5 machines | 8 | 3 | 70% | 2 | 8.4 | Not started |
| 2 | **Quantisation comparison.** Sideload other GGUF quantisations of the same model (Q5_K_M, Unsloth's dynamic UD-Q4_K_XL and UD-Q5_K_XL, IQ4_XS) into the snap's `cpu` engine and run the same packs: pass@1, tokens per second, memory. | Uses the snap's documented sideload (`env.model-file`). On a 36 GB Mac the VM can hold files up to about 22 GB; Q8_0 (32.5 GB) does not fit. Confidence is higher because the sizes and the sideload steps are checked | 5 | 2 | 80% | 1 | 8.0 | Not started (file sizes checked) |
| 3 | **Bigger standards pack.** Add tasks from further published standards that ship examples or schemas (for example ISO 20022 messages), and run the same packs on a cloud model for comparison. | Uses the existing graders and pass@k reporting | 6 | 3 | 80% | 2 | 7.2 | Not started |
| 4 | **Two harnesses, one rulebook.** ECC loaded in Claude Code (cloud) and in Qwen Code CLI (local snap), same eval pack. | ECC marks its Qwen adapter as experimental. Its Qwen install adds about 10,800 tokens of always-loaded context | 5 | 2 | 50% | 1 | 5.0 | Not started (install checked against a local test server) |
| 5 | **Shared team server.** Set the snap's `http.host` to `0.0.0.0` behind a reverse proxy with authentication, for several users. | The snap listens on 127.0.0.1 only by default. One server could serve a whole team, so reach is high; authentication and capacity add effort | 8 | 2 | 60% | 2 | 4.8 | Not started |
| 6 | **PL/SQL explainer.** Generate plain-English docs and a dependency list for legacy PL/SQL packages. | Useful for any team that maintains old PL/SQL | 7 | 2 | 60% | 2 | 4.2 | Not started |
| 7 | **Code Q&A with embeddings.** Pair the Nomic Embed Text snap (port 8348) with Qwen3 Coder to answer questions about a codebase. | Both run locally | 6 | 2 | 60% | 2 | 3.6 | Not started |

Next: offline install, quantisation comparison and bigger standards pack, in that order.

## Background for the quantisation comparison

Published tests found small accuracy losses from quantisation. Over 500,000 evaluations of Llama 3.1 (8B, 70B, 405B) found 99.9% recovery for 8-bit and 98.9% for 4-bit on coding tasks ([Kurtic et al., arXiv:2411.02355](https://arxiv.org/abs/2411.02355)). LLM.int8() ran models up to 175B parameters in 8-bit without performance degradation ([Dettmers et al., NeurIPS 2022](https://arxiv.org/abs/2208.07339)). Those tests used FP8, INT8 and GPTQ-style INT4 formats. The comparison checks whether the GGUF K-quants used by llama.cpp behave the same on this lab's tasks.

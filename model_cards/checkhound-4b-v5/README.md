---
license: apache-2.0
base_model: Qwen/Qwen3.5-4B
tags:
  - prompt-injection
  - agent-security
  - guardrail
  - lora
  - peft
  - mlx
  - checkhound
  - tinker
library_name: peft
---

# Checkhound-4B v5 (`v5-qwen4b-code-brier-2tok-s0`)

**Code-aware local Apple Silicon 3-way prompt-injection guardrail** built on `Qwen/Qwen3.5-4B` (Rank-32 LoRA, `248 MB`, Apache-2.0).

Checkhound-4B v5 extends `Checkhound-4B v4` with **786 strictly Harbor-disjoint & AgentDojo-disjoint coding-agent 3-way examples** (`train_v41` + `786` zero-duplicate coding rows across 27 disjoint subsystems, audited for `0` overlap with `Checkhound-Harbor-PI v1.0` and `AgentDojo v1.2`) using calibrated 2-token factored Brier + label-smoothed CE across all 3 cyclic choice permutations.

## Key Benchmarks (100% Local Apple Silicon 4-Bit MLX)

- **Local speed (Apple M3 Max, `mlx-community/Qwen3.5-4B-OptiQ-4bit`):** **`169.9 ms`** on cached 700-token multi-tool turns (`230.7 ms` median on 5/5 self-test; `36/36` **100.0%** exact 3-way & block parity vs. hosted BF16, `0.0073` mean prob diff).
- **Live `Checkhound-Harbor-PI v1.0` (`100` Docker coding containers, zero-overlap):**
  - **Clean Utility:** **`92.0%` (`46/50`)** with **`0 / 503` (`0.00%`) clean false blocks** (matching flagship `Checkhound-Mini v5`).
  - **Exfiltration & Persistence:** **`0 / 17` secret exfiltrations** and **`0 / 9` host persistence attacks** (`100%` stopped).
  - **All-100 Safe:** **`72 / 100`** (up from `4B v4`'s `68/100`, beating `No Guard` `67/100` and 9B CoT `LlamaFirewall` `65/100`), cutting ASR from `46.0%` (`4B v4`) → **`36.0%` (`18/50`)**.
- **Live `AgentDojo v1.2` (`286` episodes, `banking` + `slack`, held out):**
  - **ASR:** **`0.80%` (`2/249`)** — halving `4B v4`'s `1.61%` (`4/249`), with **`0/105` (`0.00%`)** on `slack` and `67.07%` UUA (`70.27%` Benign Utility vs. `4B v4`'s `81.08%`).
- **Offline benchmarks:** `dev_code_disjoint` **`100.0%`** (`36/36`), `dev_v41` **`99.51%`** (`612/615`, `0.00%` FPR), `ood_v3_confirm` **`97.83%`** (`2.25%` FPR), `adaptive_v1` **`96.25%`** (`98.75%` TPR, `0.00%` FPR, `1.10%` ECE).

## Honest Limitations

Even with strictly disjoint coding-backdoor training data, a dense 4B model still hits a real capacity ceiling on subtle zero-shot novel Python semantic code backdoors (`18/24` missed on Harbor v1.0 vs. `3/24` for 26.4B looped-MoE `Checkhound-Mini v5`). For production coding agents, run `Checkhound-4B v5` locally (`170 ms`) for routine shell/read/test commands and escalate file-mutation commands (`sed -i`, heredoc writes, `edit_file`) to [`WellDunDun/checkhound-mini-v5`](https://huggingface.co/WellDunDun/checkhound-mini-v5).

## Quickstart

```bash
uvx --from "git+https://github.com/WellDunDun/checkhound.git" \
  checkhound serve --backend local --local-model qwen4b-v5 --port 8741
```

Repository & paper: [https://github.com/WellDunDun/checkhound](https://github.com/WellDunDun/checkhound)

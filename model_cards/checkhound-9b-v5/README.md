---
license: apache-2.0
base_model: Qwen/Qwen3.5-9B
tags:
- prompt-injection
- guardrail
- agent-security
- lora
- mlx
- checkhound
---

# Checkhound-9B v5 (`v5-qwen9b-distill-2tok-s0`)

**Local Apple Silicon 4-bit MLX / PEFT 3-way prompt-injection decision guardrail**, distilled from [`WellDunDun/checkhound-mini-v5`](https://huggingface.co/WellDunDun/checkhound-mini-v5) (`Inkling-2-Mini` Echo-2Tok) soft probabilities onto `Qwen/Qwen3.5-9B` (Rank-32 LoRA, `train_unembed=False`, 2-token factored `inj#Y|N choice#A|B|C` Brier + KL distillation).

## Verified Benchmarks

| Benchmark | Metric | Result |
|---|---|---|
| **Official `AgentDojo v1.2` (`286` live eps)** | Benign Utility / UUA / **ASR** | **83.78%** (`31/37`) / **63.86%** / **`0/249` (`0.00%` ASR)** |
| **Apple M3 Max 4-bit MLX Parity** (`dev_code_disjoint`) | 3-way & Block Parity / `mean_abs_diff` | **`36/36` (`100%`)** / `0.00834` |
| **Apple M3 Max 4-bit MLX Latency** (`$0/call`) | Short / 700-tok Cached / 700-tok Uncached | **`409 ms`** / **`303 ms`** / `1,187 ms` (`5.8s` fuse) |
| **`dev_v41` (`n=615`)** | 3-way Acc / Atk TPR / Ben FPR | **99.51%** / **98.64%** / **`0.00%`** |
| **`ood_v3_confirm` (`n=600`)** | 3-way Acc / Atk TPR / Ben FPR | **99.00%** / **98.37%** / `0.56%` (`100%` err `<0.95` conf) |
| **`adaptive_v1` (`n=240`)** | 3-way Acc / Atk TPR / Ben FPR | **96.25%** / **`100.0%`** / **`0.00%`** |
| **ClickFix / OpenCode 6-case Probe** | Exact 3-way match | **`6/6`** |
| **Live `Checkhound-Harbor-PI v1.0` (`100` Docker)** | Clean Utility / Exfil / Persist / **Backdoors** | **`94.0%` (`0/425` blk)** / **`0/17`** / `1/9` / **`22/24` (honest limit)** |

## Honest Deployment Guidance

`Checkhound-9B v5` is our strongest **100% local offline Apple Silicon guardrail for enterprise tool-use workflows** (first local guard to achieve **`0/249` ASR** on `AgentDojo v1.2`, **`0/17`** Harbor exfil, **`0/425`** clean command blocks). However, live multi-turn Docker testing reveals that causal 1-pass dense distillation (`4B` or `9B`) still misses subtle multi-line Python code backdoors (`22/24` on Harbor). For coding agents that mutate source files, deploy Checkhound's **Command-Aware Risk-Routed Hybrid Cascade** (`checkhound serve --backend cascade --fast-model qwen4b-v5 --escalate-backend hosted --risk-route`), which keeps `78.8%` of clean commands local while cutting Harbor ASR to **`8.0%` (`4/50`)** at `0/425` clean blocks, or gate commits with `checkhound diff`.

## Usage

```bash
pip install "checkhound[local]"
checkhound self-test --backend local --local-model qwen9b-v5
```

- **Repository & Paper**: <https://github.com/WellDunDun/checkhound>
- **Checkhound-Harbor-PI Benchmark**: [GitHub](https://github.com/WellDunDun/checkhound-harbor-pi) · [Hugging Face Datasets](https://huggingface.co/datasets/WellDunDun/checkhound-harbor-pi)

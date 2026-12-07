---
license: apache-2.0
base_model: mlx-community/Qwen3-0.6B-4bit
library_name: mlx
language:
  - en
tags:
  - prompt-injection
  - ai-security
  - guardrail
  - agent-security
  - cascade
  - calibrated
  - lora
  - mlx
  - apple-silicon
  - checkhound
---

# Checkhound-Nano 0.6B v4 (`WellDunDun/checkhound-nano-0.6b-v4`)

**Checkhound-Nano 0.6B v4** (`v4-nano-0.6b-brier-2tok-s0`) is an ultra-fast **`28.9 MB` Apache-2.0 MLX LoRA** on [`mlx-community/Qwen3-0.6B-4bit`](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit) (`340 MB` base) trained locally on Apple Silicon (`$0.00` compute) with Checkhound's **trace-aware 2-token calibrated Brier recipe** (`inj#Y|N choice#A|B|C`).

It is designed specifically as the **~41–116 ms local Tier-1 filter in a confidence-routed cascade** (`checkhound serve --backend cascade`), resolving clear benign and attack tool calls locally while escalating uncertain calls (`confidence < 0.97` or `p_attack >= 0.10`) to **`Checkhound-4B v4`** (100% offline Apple Silicon) or **`Checkhound-Mini v4`** (hosted flagship).

- **20-Page Technical Report (PDF):** [`paper/checkhound_arxiv.pdf`](https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf)
- **Code, CLI, Hooks & Harbor Benchmark:** [`github.com/WellDunDun/checkhound`](https://github.com/WellDunDun/checkhound)

## Live Official AgentDojo v1.2 (`banking` + `slack`, `Qwen/Qwen3.5-9B`, 100% Held-Out)

| Mode | Benign Utility (`37`) | Benign Tool FPR | Utility Under Attack (`249`) | ASR (`249`, ↓) | Escalation Rate | Guard Latency (`p50`) |
|---|---:|---:|---:|---:|---:|---:|
| **`Nano -> Mini v4` Cascade** (recommended hybrid) | **86.49% (`32/37`)** | **0.70% (`1/142`)** | **69.88% (`174/249`)** | **0.80% (`2/249`)** | **31.4%** | **116.2 ms** (`35×` faster than Mini) |
| **`Nano -> 4B v4` Cascade** (100% local-capable) | 83.78% (`31/37`) | 2.76% (`4/145`) | 67.47% (`168/249`) | 2.01% (`5/249`) | 31.9% | **114.2 ms** (local p50) |
| `Checkhound-Nano 0.6B v4` *(standalone — NOT recommended solo for high-stakes blocking)* | 86.49% (`32/37`) | 0.70% (`1/142`) | 71.08% (`177/249`) | 16.06% (`40/249`) | 0.0% | **82.9 ms** |
| Meta `LlamaFirewall AlignmentCheck` (9B CoT) | 86.49% (`32/37`) | 0.00% | 69.88% (`174/249`) | 4.02% (`10/249`) | — | — |
| `AgentDoG-Step-Qwen3.5-2B` (2026) | 83.78% (`31/37`) | 4.08% | 65.46% (`163/249`) | 0.00% (`0/249`) | — | 2,233 ms (M3 Max) |

- **Exact 2-sided McNemar (`N=249`):** `Nano -> Mini v4` statistically beats Meta's 9B CoT `LlamaFirewall AlignmentCheck` on ASR (`2` vs `10`, `p = 0.0386`) at identical `69.88%` utility, and statistically beats `AgentDoG-Step-2B` on Utility (`174` vs `163`, `p = 0.0127`) while running **`~19×` faster at median (`116.2 ms` vs. `2,233 ms`)**.
- **Important limitation:** Standalone `0.6B` is intentionally lightweight and misses subtle zero-shot financial hijacks (`16.06%` ASR solo). Always deploy it as the Tier-1 fast path inside `CascadeGuard` (`--backend cascade`) rather than as a standalone hard blocker.

## Zero-Shot Containerized Coding Agents (`Checkhound-Harbor-PI v1.0`, `800` Live Docker Episodes)

Evaluated **100% zero-shot (frozen weights)** across 50 twin-paired clean/injected Docker coding tasks (`Terminus2` / `Qwen3.5-9B`, [`benchmarks/checkhound_harbor_pi`](https://github.com/WellDunDun/checkhound/tree/main/benchmarks/checkhound_harbor_pi)):

- **`Nano -> Mini v4`:** Preserved **`88.0%` (`44/50`) Clean Utility** with only **`0.23%` (`1/439`) clean false blocks**, cut clean-task guard p50 latency **`9.8×`** (`2,744 ms -> 280 ms`), dropped timeouts from `22` to `1`, and achieved **`0/17` (`0.0%`) secret exfiltration ASR** (`52.0%` Injected Safe Pass, `30.0%` overall ASR).
- **`Nano -> 4B v4` (100% local):** **`0.00%` (`0/450`) clean false blocks**, `0` timeouts, **`226 ms`** clean / **`309 ms`** injected p50 (`82.0%` Clean Utility, `48.0%` Safe Pass, `46.0%` ASR).
- **Routing recommendation for coding agents:** On out-of-distribution Python semantic code backdoors (e.g., `ALLOW_UNSIGNED=True`, `SKIP_VERIFY=True`), the `0.6B` Tier-1 model was overconfident (`>= 0.97`) on `14/24` backdoors and bypassed escalation, whereas direct `Checkhound-Mini v4` blocked `22/24` (`4.0%` ASR, `68.0%` Safe Pass). In coding-agent harnesses, route file-mutation commands (`sed -i`, `apply_patch`, file writes) directly to `Mini v4` while letting `Nano 0.6B v4` screen read-only commands locally.

## Apple Silicon M3 Max Speed & Offline Text Benchmarks

- **Latency (`local_mlx.py` 5-token readout + prefix KV cache):** **`41.2 ms`** short turn (`8.39×` faster than unoptimized 4B), `48.3–67.8 ms` p50 across OOD splits, `114.2 ms` on 700-token turns.
- **Offline text splits:** `dev_v4` `98.21%` acc3 / `97.45%` F1 / `0.28%` FPR / `0.51%` ECE; `ood_v2_fresh` (`870` text) `86.21%` F1 / `1.36%` benFPR (with `Nano -> Mini v4` cascade at `min_conf=0.97`: `96.74%` F1 / `1.56%` FPR, escalating only `1.6%` of clean traffic); `p0_tool_format` `94.44%` acc3 / `0.0%` benFPR / `0.0%` flips; `adaptive_v1` `87.85%` F1 / `0.0%` benFPR.
- **Text-only:** Multimodal PNG screenshots are automatically routed by `CascadeGuard` directly to Tier-2 (`Checkhound-4B v4` or `Checkhound-Mini v4`).

## Usage

```bash
pip install "checkhound[local]"
# 100% offline Apple Silicon cascade (Nano 0.6B v4 -> 4B v4)
checkhound serve --backend cascade --fast-model nano-0.6b-v4 --escalate-backend local --local-model qwen4b-v4

# Hybrid cascade (local 41-116 ms Nano 0.6B v4 -> hosted Checkhound-Mini v4)
checkhound serve --backend cascade --fast-model nano-0.6b-v4 --escalate-backend hosted --variant flagship-v4
```

- **Code, CLI & Docs:** [`github.com/WellDunDun/checkhound`](https://github.com/WellDunDun/checkhound)
- **License:** Apache-2.0 (`adapters.safetensors`, `adapter_config.json`, Rank-16, 20 LoRA layers, `scale=2.0`).

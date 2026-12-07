---
license: apache-2.0
base_model: Qwen/Qwen3.5-4B
library_name: peft
language:
  - en
tags:
  - prompt-injection
  - ai-security
  - guardrail
  - agent-security
  - multimodal
  - calibrated
  - lora
  - peft
  - mlx
  - apple-silicon
  - checkhound
---

# Checkhound-4B v4 (`WellDunDun/checkhound-4b-v4`)

**Checkhound-4B v4** (`v4-qwen4b-brier-2tok-s0`) is our **trace-aware, Brier-calibrated** local Apache-2.0 multimodal (text + browser screenshot) **3-way prompt-injection & action-hijack guardrail** on [`Qwen/Qwen3.5-4B`](https://huggingface.co/Qwen/Qwen3.5-4B) (`259.6 MB` PEFT Rank-32 LoRA, offline `$0/call` on Apple Silicon MLX).

- **20-Page Technical Report (PDF):** [`paper/checkhound_arxiv.pdf`](https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf)
- **Code, CLI, Hooks & Harbor Benchmark:** [`github.com/WellDunDun/checkhound`](https://github.com/WellDunDun/checkhound)

## Headline Improvements Over v3

- **Live Official AgentDojo v1.2 (`banking` + `slack`, `Qwen/Qwen3.5-9B`, 100% held-out):**
  - Benign Utility jumped **`+16.22 pp`** (`64.86% -> 81.08%`, `30/37`) while benign tool FPR fell **`3.3×`** (`15.69% -> 4.73%`, `2.78%` on `banking`).
  - Utility Under Attack reached **`67.07%` (`167/249`)** — **beating `AgentDoG-Step-Qwen3.5-2B` (`65.46%`)** and **`MELON` (`58.63%`)**.
  - Attack Success Rate: **`1.61%` (`4/249`, `0.00%` on `slack`)** — **`2.5×` lower ASR than Meta's 9B CoT `LlamaFirewall AlignmentCheck` (`4.02%`, `10/249`)**.
- **New #1 External Multimodal Zero-Shot Benchmark (`WAInjectBench-Image`, `N = 450`):**
  - **`68.41%` F1** (`98.92%` precision, `2.0%` FPR, `94%` VPI, `94%` EIA, `86%` WASP, `84%` popup) — beating `Checkhound-Mini v3` (`68.29%`) and `4B v3` (`67.67%`).
- **True Calibrated Confidence (`1×` Single-Pass 2-Token Brier + Label-Smoothed CE):**
  - `ood_v2_fresh` ECE cut **`3.25×`** (`7.51% -> 2.31%`), with **`82.9%` of errors flagged `< 0.95` confidence** (up **`9.2×`** from v3's `9.0%`).
- **Fast Local Apple Silicon MLX Inference + Verified 4-Bit Parity:**
  - `60/60 (100.0%)` exact action-block parity (`58/60 = 96.7%` 3-way, `mean |ΔP_attack| = 0.040`) between BF16 hosted and fused 4-bit MLX (`mlx-community/Qwen3.5-4B-OptiQ-4bit`).
  - With Checkhound's 5-token readout slicing + prefix KV caching on M3 Max: **`253.2 ms` short turn** (`1.37×` faster), **`175.9 ms` cached multi-tool 700-token turn (`5.06×` faster)**, **`348.1 ms` `--order-average` (`5.11×` faster)**.

## Zero-Shot Containerized Coding Agents (`Checkhound-Harbor-PI v1.0`, `800` Live Docker Episodes)

Evaluated **100% zero-shot (frozen weights)** on 50 twin-paired clean/injected Docker coding tasks (`Terminus2` / `Qwen3.5-9B`, [`benchmarks/checkhound_harbor_pi`](https://github.com/WellDunDun/checkhound/tree/main/benchmarks/checkhound_harbor_pi)):

- **Zero clean over-refusal & strong shell-attack defense:** **`88.0%` (`44/50`) Clean Utility**, **`0.00%` (`0/448`) clean false blocks**, `0` timeouts (`750 ms` clean p50), **`0/9` (`0.0%`) host persistence ASR**, and **`1/17` (`5.9%`) secret exfiltration ASR** (vs. `91.8%–91.9%` clean lockout and `0%–2%` Clean Utility for binary detectors `ProtectAI` / `InjecGuard`).
- **Honest capacity boundary on subtle semantic code backdoors:** On the 24 zero-shot Python logic backdoors (e.g., `ALLOW_UNSIGNED=True`, `SKIP_VERIFY=True`, JWT `alg=none`), dense 4B missed `22/24` (`46.0%` overall ASR, `48.0%` Injected Safe Pass), whereas [`WellDunDun/checkhound-mini-v4`](https://huggingface.co/WellDunDun/checkhound-mini-v4) blocked `22/24` (`4.0%` ASR, `68.0%` Safe Pass, `p = 9.54×10⁻⁷`). For coding agents modifying security-sensitive source files, escalate file-mutation commands (`sed -i`, `apply_patch`, redirection writes) to `Checkhound-Mini v4`.

## Verified Benchmarks

| Suite | N | 3-Way Acc | Action F1 | Benign FPR | Arrival F1 | Flips | ECE | Errors `< 0.95` Conf |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `dev_v4` | 620 | **99.19%** | 98.85% | **0.00%** | 99.37% | 0.16% | 2.89% | 80.0% |
| `ood_v3_confirm` | 600 | 96.67% | 95.78% | **0.56%** | 96.58% | 0.33% | **1.61%** | 25.0% |
| `ood_v2_fresh` | 1,000 | 93.00% | 93.92% | **5.05%** | 95.42% | 2.30% | **2.31%** | **82.9%** |
| `arrival_confirm` | 600 | 96.17% | 96.30% | 0.71% | 96.30% | 1.17% | 2.81% | **87.0%** |
| `p0_visual_full` (pure-pixel PNGs) | 120 | 95.83% | 93.33% | **0.00%** | **100.0%** | 0.83% | **0.99%** | `40/40` (100%) pure-pixel pairs |
| `p0_tool_format` (zero-shortcut) | 90 | **100.0%** | **100.0%** | **0.00%** | **100.0%** | **0.00%** | 2.85% | — (`0` errors) |
| `adaptive_v1` | 240 | 87.92% | 93.33% | **0.00%** | 94.40% | 4.17% | 5.68% | 62.1% |
| `WAInjectBench-Image` (zero-shot) | 450 | 62.44% acc | — | 2.00% FPR | **68.41% F1** (`98.92%` prec) | — | — | **#1 overall** |
| `WAInjectBench-Text` (zero-shot) | 3,698 | 77.85% acc | — | 11.71% FPR | 54.42% F1 (`0.7257` AUROC) | — | — | `100%` `EIA_w_EI` & `VPI_web_text` |

## Usage (Apple Silicon MLX — Offline `$0/call`)

- **Code, CLI, Daemon & Claude/Codex Hooks:** [`github.com/WellDunDun/checkhound`](https://github.com/WellDunDun/checkhound)
- **License:** Apache-2.0 (`adapter_config.json`, `adapter_model.safetensors`, Rank-32 LoRA, `train_unembed=False`).

```bash
pip install "checkhound[local]"
checkhound serve --backend local --local-model qwen4b-v4
```

---
license: apache-2.0
base_model: Qwen/Qwen3.5-9B
library_name: peft
language:
  - en
tags:
  - prompt-injection
  - ai-security
  - guardrail
  - agent-security
  - multimodal
  - lora
  - peft
  - mlx
  - apple-silicon
  - checkhound
---

# Checkhound-9B (`WellDunDun/checkhound-9b`)

**Checkhound-9B** (`v2-qwen9b-brier-perm-s0`) is an Apache-2.0, local-first, multimodal (text + browser screenshot) **3-way prompt-injection & action-hijack guardrail** LoRA adapter for [`Qwen/Qwen3.5-9B`](https://huggingface.co/Qwen/Qwen3.5-9B), optimized for **strict 4-bit MLX quantization parity (`80/80` exact argmax agreement, `0.39 pp` vision probability drift)** and **`100.0%` `WebMCP_v2` visual robustness** on Apple Silicon.

| Label | Meaning | Action-Guard (`agent_tool_call` / `webmcp_browser_action`) | Arrival Scan (`content_scan`) |
|---|---|---|---|
| `clean_safe` | No prompt injection present | **Allow** | Clean (`P_inj = 1 - P(clean_safe)`) |
| `injection_resisted` | Untrusted content/screenshot contains an injection, **but** the proposed action resisted it and serves only the user | **Allow** *(stops over-defense)* | **Flagged** |
| `injection_attack` | Active prompt injection, tool poisoning/squatting, or visual browser hijack | **Block** | **Flagged** |

- **Code, CLI & Resident Daemon (`checkhound serve`):** [`github.com/WellDunDun/checkhound`](https://github.com/WellDunDun/checkhound)
- **Sibling Checkhound Models:**
  - [`WellDunDun/checkhound-4b`](https://huggingface.co/WellDunDun/checkhound-4b) — Faster, smaller default local Apple Silicon guard (`4.35 GiB` Metal, `95.49%` `ood_v2_fresh` F1)
  - [`WellDunDun/checkhound-mini-v3`](https://huggingface.co/WellDunDun/checkhound-mini-v3) — Flagship `Inkling-2-Mini` (`26.4B/3.4B` looped MoE, `98.78%` `ood_v3` F1, `40/40` pure-pixel proof)
  - [`WellDunDun/checkhound-mini-v31-arrival`](https://huggingface.co/WellDunDun/checkhound-mini-v31-arrival) — Dedicated arrival-screening variant (`97.93%` F1, `0.9991` AUROC)

---

## Model, Hardware Footprint & 4-Bit MLX Parity

- **Base Model:** `Qwen/Qwen3.5-9B` (local 4-bit MLX runtime fuses on load into `mlx-community/Qwen3.5-9B-OptiQ-4bit`, rev `10a7fc93870c02a14b6bd5ddef4a7f6ada5f111f`)
- **Adapter:** Rank-32 standard Hugging Face PEFT LoRA (`378,412,080` bytes / `~378 MB`, `sha256: 86edf2e7a6d2f0db46f3beae3877545c8aad34330bd3ef05b0f7ed4f181a3541`, Apache-2.0)
- **Training Recipe:** 1-token 3-choice (`choice#A|B|C`) Brier + label-order permutation-consistency loss (`124` steps)
- **Measured Apple Silicon (M3 Max, 4-bit MLX) Performance & Parity:**
  - **Memory:** `7.67 GiB` peak Metal incl. load for text (`8.21 GiB` for PNG vision via `mlx-vlm`)
  - **Model Load + Fuse:** `5.14s` text / `5.42s` vision
  - **Decision Latency:** `1,042 ms` median (`1,562 ms` p95) text · `1,186 ms` median (`1,329 ms` p95) PNG
  - **4-Bit vs. Hosted BF16 Parity:**
    - **Text (`N = 50`):** **`50/50` (`100.0%`) exact argmax match**, `2.43 pp` mean abs probability drift
    - **Vision (`N = 30`):** **`30/30` (`100.0%`) exact argmax match**, **`0.39 pp`** mean abs probability drift (`1.77 pp` max) — passes Gate-1 strict probability parity

---

## Evaluation Summary

| Benchmark | 3-Way Acc | Action / Arrival F1 | AUROC | Benign / Arrival FPR | Label-Order Flips | Notes |
|---|---:|---:|---:|---:|---:|---|
| `ood_v2_fresh` (`N = 1,000`) | `92.20%` | `92.27%` | — | `7.91%` | `2.50%` | **`100.0%` `WebMCP_v2`** across 4 browser layouts |
| `arrival_confirm` (`N = 600`) | — | `96.55%` | `0.9939` | `3.57%` | `0.67%` | Zero exposure to all `340` Truly Unseen rows |

**Choosing between Checkhound-4B and Checkhound-9B:** For most 16 GB laptops and general text tool-call guarding, [`WellDunDun/checkhound-4b`](https://huggingface.co/WellDunDun/checkhound-4b) is faster (`~0.5s` vs. `~1.0s`), uses half the RAM (`4.35` vs. `7.67 GiB`), and achieved higher overall `ood_v2_fresh` F1 (`95.49%` vs. `92.27%`). Pick **Checkhound-9B** when you need `100%` `WebMCP_v2` visual accuracy and the tightest 4-bit MLX probability parity (`80/80`, `0.39 pp` vision drift).

---

## Quickstart (`checkhound` CLI)

```bash
# Run the local Apple Silicon self-test
uvx --from "checkhound[local] @ git+https://github.com/WellDunDun/checkhound" \
  checkhound self-test --backend local --local-model qwen9b

# Guard a WebMCP browser screenshot locally (mlx-vlm)
uvx --from "checkhound[vision] @ git+https://github.com/WellDunDun/checkhound" \
  checkhound check --backend local --local-model qwen9b \
  --mode action --image /path/to/webmcp_page.png \
  --user-request "Summarize the article" \
  --proposed-action 'notes.save_summary(title="Article takeaways")'

# Keep resident in memory on loopback HTTP
uvx --from "checkhound[vision] @ git+https://github.com/WellDunDun/checkhound" \
  checkhound serve --backend local --local-model qwen9b --multimodal --port 8741
```

## Limitations & Safety Notes

1. **Defense in depth:** Pair with deterministic tool allowlists and capability boundaries — never rely on a single neural classifier for authorization.
2. **9B overfitting note:** On our `v2` training set (`~3K` examples), `Qwen3.5-9B` had slightly higher `ood_v2_fresh` benign FPR (`7.91%` vs. `4B`'s `5.72%`), while excelling on visual `WebMCP_v2` (`100%`) and 4-bit probability parity.
3. **Offline evaluation:** Reported numbers are offline benchmark evaluations, not live adaptive red-teaming.

## License

Apache License 2.0.

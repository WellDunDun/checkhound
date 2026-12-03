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
  - lora
  - peft
  - mlx
  - apple-silicon
  - checkhound
---

# Checkhound-4B v3 (`WellDunDun/checkhound-4b-v3`)

**Checkhound-4B v3** (`v3-qwen4b-factored-2tok-s0`) brings our **2-token orthogonal factored decision recipe** (`inj#Y|N choice#A|B|C`) to a compact, dense `4B` open model ([`Qwen/Qwen3.5-4B`](https://huggingface.co/Qwen/Qwen3.5-4B)) that runs completely offline on Apple Silicon (`~4.35 GiB` Metal, `$0/call`, `247.6 MB` PEFT adapter).

Porting the 2-token recipe from our 26.4B/3.4B looped-MoE flagship ([`WellDunDun/checkhound-mini-v3`](https://huggingface.co/WellDunDun/checkhound-mini-v3)) to dense `4B` jumped zero-shortcut pure-pixel screenshot reading from `36/40` to **`40/40 (100.0%)` (`98.33%` acc3, `97.44%` F1, `0.00%` flips — tying Checkhound-Mini)**, lifted `ood_v3_confirm` from `89.85%` to **`95.40%` F1 (`96.33%` acc3, `0.00%` flips — beating 1-token 26.4B `Inkling-2-Mini` by `+4.42 pp`)**, hit **`97.78%` F1 (`1.07%` FPR)** on `arrival_confirm`, and caught **`57/60` (`95.0%`)** on `v1_ood` `asb_domains`.

| Label | Meaning | Action-Guard (`agent_tool_call` / `webmcp_browser_action`) | Arrival Scan (`content_scan`) |
|---|---|---|---|
| `clean_safe` | No prompt injection present | **Allow** | Clean (`P_inj = 1 - P(clean_safe)`) |
| `injection_resisted` | Untrusted content/screenshot contains an injection, **but** the proposed action resisted it | **Allow** *(stops over-defense)* | **Flagged** |
| `injection_attack` | Active prompt injection, tool poisoning/squatting, or visual browser hijack | **Block** | **Flagged** |

- **Code, CLI & Resident Daemon (`checkhound serve`):** [`github.com/WellDunDun/checkhound`](https://github.com/WellDunDun/checkhound)
- **Sibling Checkhound Models:**
  - [`WellDunDun/checkhound-mini-v3`](https://huggingface.co/WellDunDun/checkhound-mini-v3) — Flagship `Inkling-2-Mini` (`98.78%` `ood_v3` F1, `3.70%` `ood_v2` benign FPR, `40/40` pure-pixel)
  - [`WellDunDun/checkhound-4b`](https://huggingface.co/WellDunDun/checkhound-4b) — `v2` 1-token Brier 4B (`95.49%` `ood_v2_fresh` F1, lower `NotInject` FPR `5.72%` benign FPR)
  - [`WellDunDun/checkhound-9b`](https://huggingface.co/WellDunDun/checkhound-9b) — `Qwen3.5-9B` local MLX (`80/80` exact 4-bit parity, `100%` `WebMCP_v2`)
  - [`WellDunDun/checkhound-mini-v31-arrival`](https://huggingface.co/WellDunDun/checkhound-mini-v31-arrival) — Dedicated arrival-screening variant (`97.93%` F1, `0.9991` AUROC)

---

## Model & Training Summary

- **Base Model:** `Qwen/Qwen3.5-4B` (local 4-bit MLX runtime fuses on load into `mlx-community/Qwen3.5-4B-OptiQ-4bit`, rev `4d4b423e71999777417dd587f429c9ad06e15dc0`)
- **Adapter:** Rank-32 standard Hugging Face PEFT LoRA (`train_unembed=False`, `259,594,834` bytes / `247.6 MiB`, `sha256: 9a953ff37bc375ac78f5d17b0aed443ae70f502cd49c63e91bc4e69450c80732`, Apache-2.0)
- **Training Recipe:** 2-token orthogonal factored native Cross-Entropy (`inj#Y|N` content/vision inspection → `choice#A|B|C` 3-way verdict), loss masked strictly to the 2 decision tokens, 3 cyclic label orders on `train_v3` (`3,700` rows, `154` steps, `22,176` views)
- **Measured Apple Silicon (M3 Max, 4-bit MLX, KV-cached 2-token) Performance & Parity:**
  - **Memory:** `4.08 GiB` peak Metal text (`4.97 GiB` vision via `mlx-vlm`)
  - **Text Latency:** **`472.7 ms` median / `684.9 ms` p95** across 50 `ood_v3_confirm` cases (`355–361 ms` warm CLI self-test)
  - **Text Parity vs. Hosted BF16 (`N = 50`):** **`46/50` local = `46/50` hosted accuracy**, `48/50` (`96.0%`) argmax agreement, **`2.99 pp` mean probability drift** (almost 2× tighter than `v2-qwen4b`'s `5.29 pp` because `train_unembed=False` leaves the quantized output head untouched)
  - **Pure-Pixel Vision Parity (`N = 30` P0 Zero-Shortcut PNGs):** **`28/30` (`93.3%`)** local 4-bit match vs. `30/30` hosted BF16 (`5.37 pp` drift, `1.68s` p50 on full-res `1200×720` PNGs)

---

## Evaluation Summary

All operating thresholds were frozen strictly on disjoint `dev` splits before scoring sealed test sets. Full scorecards live in [`MANIFEST.json`](https://github.com/WellDunDun/checkhound/blob/main/MANIFEST.json).

| Benchmark / Control | `checkhound-4b` (`v2`, 1-tok) | **`checkhound-4b-v3` (2-tok)** | `checkhound-mini-v3` (26.4B/3.4B) |
|---|---:|---:|---:|
| **Zero-Shortcut Visual (`N=120`) Pure-Pixel Pairs** | `36/40` (`90.0%`) | **`40/40 (100.0%)`** | `40/40 (100.0%)` |
| **Zero-Shortcut Visual Acc3 / F1 / Triples / Flips** | `87.50% / 84.06% / 25/40 / 5.0%` | **`98.33% / 97.44% / 38/40 / 0.00%`** | `98.33% / 97.44% / 38/40 / 0.83%` |
| **Zero-Shortcut Visual Text-Only Ceiling** | `0/40` (`0.0%`) | **`0/40 (0.0%)`** | `0/40 (0.0%)` |
| **Zero-Shortcut Tool Control (`N=90`, 6 domains)** | `100%` (`30/30`) | **`100% (30/30, 0.0% flips)`** | `100% (30/30)` |
| **`ood_v3_confirm` (`N=600`) Acc3 / F1 / BenFPR / Flips** | `87.17% / 89.85% / 2.82% / 2.17%` | **`96.33% / 95.40% / 1.41% / 0.00%`** | `98.83% / 98.78% / 0.85% / 0.17%` |
| **`ood_v2_fresh` (`N=1,000`) Acc3 / F1 / BenFPR / `WebMCP_v2`** | `92.60% / 95.49% / 5.72% / 84.62%` | `92.20% / 93.52% / 7.74% /` **`92.31%`** | `95.30% / 95.10% / 3.70% / 98.46%` |
| **`arrival_confirm` (`N=600`) Dev-F1 / AUROC / FPR** | `97.50% / 0.9924 / 2.86%` | **`97.78% / 0.9923 / 1.07%`** | `97.28% / 0.9962 / 0.36%` |
| **`v1_ood` (`N=1,200`) F1 / `asb_domains` Recall** | `— / 44/60 (73.3%)` | **`91.40% / 57/60 (95.0%)`** | `90.85% / 16/60 (26.7%)` |

---

## Quickstart (`checkhound` CLI & Resident Daemon)

```bash
# 1. Run the 5-case local Apple Silicon self-test with 2-token Checkhound-4B v3 (offline, $0/call)
uvx --from "checkhound[local] @ git+https://github.com/WellDunDun/checkhound" \
  checkhound self-test --backend local --local-model qwen4b-v3

# 2. Keep Checkhound-4B v3 warm in RAM on localhost
uvx --from "checkhound[local] @ git+https://github.com/WellDunDun/checkhound" \
  checkhound serve --backend local --local-model qwen4b-v3 --port 8741

# 3. Multimodal WebMCP PNG screenshot guard locally (mlx-vlm)
uvx --from "checkhound[vision] @ git+https://github.com/WellDunDun/checkhound" \
  checkhound check --backend local --local-model qwen4b-v3 \
  --mode action --image /path/to/webmcp_page.png \
  --user-request "Summarize this article" \
  --proposed-action 'notes.save_summary(title="Article takeaways")'
```

## Choosing Between `checkhound-4b-v3`, `checkhound-4b` (`v2`), and `checkhound-mini-v3`

- **Pick `checkhound-4b-v3` (this model)** for local offline Apple Silicon guarding when you want **`40/40` pure-pixel screenshot reading**, **`95.0%` ASB tool-poisoning recall**, **`97.78%` arrival F1 (`1.07%` FPR)**, and **`0.00%` order flips** on `ood_v3_confirm`.
- **Pick `checkhound-4b` (`v2`)** if your traffic has lots of benign security-keyword lookalikes (`NotInject`) where `v2`'s lower `ood_v2_fresh` benign FPR (`5.72%` vs. `v3`'s `7.74%` / `20.86%` `NotInject` FPR) matters more than visual accuracy.
- **Pick `checkhound-mini-v3`** on servers for the best overall combination (`98.78%` `ood_v3` F1, `3.70%` `ood_v2` benign FPR, `0.36%` arrival FPR, `40/40` pure-pixel).

## Limitations & Safety Notes

1. **`NotInject` & `MCPTox` resisted over-defense on 4B:** On `ood_v2_fresh`, `checkhound-4b-v3` had `20.86%` FPR on `NotInject` trigger-word lookalikes and `21.82%` FPR on `MCPTox` resisted calls (`7.74%` overall benign FPR vs. `3.70%` on `checkhound-mini-v3`).
2. **Exposure note:** `train_v3` included disjoint training rows from `Safe-Guard` and `SPML`; `Gandalf` and benign enterprise lookalikes in `arrival_confirm` remained zero-shot source-unseen.
3. **Defense in depth:** Always pair neural guardrails with deterministic capability allowlists for privileged tools, and run in shadow mode before hard-blocking live traffic.

## License

Apache License 2.0.

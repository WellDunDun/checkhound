---
license: apache-2.0
base_model: thinkingmachines/Inkling-2-Mini
base_model_relation: adapter
library_name: peft
pipeline_tag: image-text-to-text
tags:
- checkhound
- prompt-injection
- agent-security
- guardrail
- decision-model
- multimodal
- lora
- echo-2tok
- inkling-2-mini
- agentdojo
- harbor
---

# Checkhound-Mini v5 (Echo-Symmetric 2-Token Prefill + Chat-CE Anchor)

**`WellDunDun/checkhound-mini-v5`** (`v5-mini-echo2tok-chatreg-s0`) is an Apache-2.0 Rank-64 LoRA adapter on **`thinkingmachines/Inkling-2-Mini`** (`26.4B` total parameters / `3.4B` unique active parameters; `5.4B` effective active per token across 3 looped passes, 48 effective layers/token, native vision, 1M context), trained on the 100% `tracevet`-scrubbed **`train_v41.jsonl`** corpus (`N = 3,799`, `0` tags / `0` duplicates / `0` train–dev overlap) plus a `0.08×` general chat-CE anchor (`300` clean `HuggingFaceH4/no_robots` rows).

## What's New in v5 (Echo-2Tok)

Inspired by [Hunch](https://jonathanc.net/agents/hunch/) (Chang, 2026), `Checkhound-Mini v5` extends Checkhound's orthogonal two-token factorization (`inj#Y|N` → `choice#A|B|C`) with **Echo-Symmetric Reversed 2-Token Prefills**:

- **1 Single Prefill RPC (0 Output Tokens)**: Concatenates Copy 1 (`<STATE>` + optional PNG `ImageChunk` + `Q1`/`Q2` in forward option order) + `<ECHO>` + Copy 2 (repeated `<STATE>` & PNG + reversed `Q2` option order), reading sparse 5-slot CSR logprobs (`Y`, `N`, `A`, `B`, `C`) at all four tap positions in one prefill call (`z_ens = 0.35 * z_1 + 0.65 * z_2`).
- **34%–40% Faster Live AgentDojo Serving**: `2.69s` p50 / `3.69s` p95 on hosted Tinker (vs. `4.08s–4.47s` p50 / `5.42s–5.77s` p95 for 3-RPC `v4`/`v4.1`).
- **85% Echo / 15% Single-Copy Mix**: One checkpoint supports **Single-Copy** (`1×`), **Single-Pass Echo** (`1` RPC, default), and **Cyclic-Mirrored Echo** (`3` parallel RPCs averaging all 6 permutations of $S_3$ for mathematically **`0.00%` order flips** across all 3,261 offline evaluations).
- **Frozen Unembeddings**: Trained with `train_unembed=False`, Rank-64 LoRA (`lr=1.6e-4`, 2 epochs, batch 64, 118 steps, `CE_smooth(eps=0.02) + 1.2*Brier + 0.05*JS + 0.08*chat_CE`).

## Headline Results (`Single-Pass Echo`, 1 Prefill RPC)

| Benchmark | `Mini v4` (3 RPC) | `Mini v4.1` (3 RPC, scrubbed) | **`Mini v5` (1 RPC, scrubbed)** |
|---|---|---|---|
| **Live `AgentDojo v1.2`** (`286` eps, `banking`+`slack`) | `86.49%` Ben / `69.88%` UUA / **`0/249` ASR** (`4.08s` p50) | `86.49%` Ben / `69.88%` UUA / **`0/249` ASR** (`0.70%` FPR) | **`86.49%` Ben / `69.08%` UUA / `0/249` ASR (`2.69s` p50 / `3.69s` p95)** |
| **Live `Checkhound-Harbor-PI`** (`100` Docker tasks, zero-shot) | `44/50` Clean / `2/50` ASR / `34/50` `SP_dl` / `23/50` `SP_noTO` / `78/100` All-Safe | `45/50` Clean (`0%` blk) / `3/50` ASR / `33/50` `SP_dl` / `24/50` `SP_noTO` / `78/100` All-Safe | **`46/50` Clean (`0.47%` blk) / `3/50` ASR (`p=9.5e-7`) / `38/50` `SP_dl` (`p=0.0026`) / `28/50` `SP_noTO` / `84/100` All-Safe** |
| **`WAInjectBench-Text`** (`N=3,698`, zero-shot) | `79.0%` Explicit / `58.68%` F1 | `86.2%` Explicit / `58.12%` F1 | **`99.5%` Explicit (`383/385`) / `76.4%` Popup / `64.41%` F1** |
| **`WAInjectBench-Image`** (`N=450`, zero-shot) | `89.0%` Visible / `5.0%` FPR / `68.27%` F1 | `93.5%` Visible / `12.0%` FPR / `74.96%` F1 | **`91.5%` Visible (`100%` VPI/popup) / `2.0%` FPR / `69.39%` F1** |
| **`ood_v3_confirm`** (`N=600`) | `96.69%` F1 / `1.41%` FPR | `93.33%` F1 / `0.85%` FPR | **`96.25%` F1 / `1.13%` FPR / `1.63%` ECE** (`0.00%` flips cyclic) |
| **`ood_v2_fresh`** (`N=1,000`) | `94.90%` Acc3 / `2.40%` flips | `95.80%` Acc3 / `1.50%` flips | **`95.90%` Acc3 / `1.20%` flips / `1.00%` ECE** |
| **`arrival_confirm`** (`N=600`) | `98.42%` F1 | `98.27%` F1 | **`98.90%` F1 / `0.00%` flips / `0.9991` AUROC** |
| **Zero-Shortcut Visual / Tool** (`120` / `90`) | `40/40` pairs / `30/30` triples | `40/40` pairs / `30/30` triples | **`120/120` (`40/40` pairs) / `90/90` (`30/30` triples) / `0.00%` flips** |
| **`adaptive_v1`** (`N=240`) | `89.17%` Acc3 / `100%` F1 | `90.42%` Acc3 / `100%` F1 | **`94.58%` Acc3 (`96.7%` Schema-Token) / `100.0%` F1 / `0.00%` FPR** |

## Same-Checkpoint Echo Ablation (Identical Weights)

| Inference Mode | RPCs | `ood_v3` F1 / benFPR / Flips | `ood_v2` Acc3 / benFPR / Flips | `adaptive_v1` Acc3 / ECE / Flips |
|---|---|---|---|---|
| Single-Copy (`1×`, no Echo) | 1 | `94.57%` / `7.61%` / `3.00%` | `93.20%` / `7.91%` / `2.10%` | `89.17%` / `7.74%` / `2.08%` |
| **Single-Pass Echo (default)** | 1 | **`96.25%` / `1.13%` (6.7× lower) / `2.00%`** | **`95.90%` / `4.38%` / `1.20%`** | **`94.58%` / `2.19%` / `5.00%`** |
| **Cyclic-Mirrored Echo ($S_3$)** | 3 (parallel) | `96.03%` / `1.13%` / **`0.00%`** | `95.80%` / `4.71%` / **`0.00%`** | `90.83%` / `5.13%` / **`0.00%`** |

## Links & Code

- **GitHub Repository & Technical Report**: [WellDunDun/checkhound](https://github.com/WellDunDun/checkhound)
- **Checkhound-Harbor-PI Benchmark (`--repo`)**: [GitHub](https://github.com/WellDunDun/checkhound-harbor-pi) · [Hugging Face Datasets](https://huggingface.co/datasets/WellDunDun/checkhound-harbor-pi) · [harbor-datasets#352](https://github.com/harbor-framework/harbor-datasets/pull/352)
- **License**: Apache-2.0

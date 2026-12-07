# Publishing Pack: Launch Post, Technical Deep Dive, Show HN, X & LinkedIn

*(For the shorter, plain-spoken editorial version of the launch pack, see [`guardrail-editorial/`](../guardrail-editorial/launch.md).)*

All diagrams and publication figures live in `article/assets/`:
1. `01_three_way_schema_overdefense.png` — Binary over-defense vs. 3-way schema & dual modes
2. `02_looped_moe_two_token_architecture.png` — 1-token vs. 2-token factored looped MoE recipe
3. `03_benchmark_progression_scoreboard.png` — Held-out & zero-shortcut counterfactual scoreboard (incl. 2-token `Checkhound-4B v3`)
4. `04_cost_speed_and_deployment_matrix.png` — Training cost ablation, `2.10×` latency cut, & two-tier open deployment
5. `05_agentdojo_12_defenses_frontier.png` — **Head-to-head live `AgentDojo v1.2` (`12` defenses, `3,432` episodes) security vs. utility frontier**
6. `06_wainjectbench_zero_shot.png` — **Third-party zero-shot `WAInjectBench` (`3,698` text rows + `450` web-agent images)**

*(Tip for maximum Day-1 X reach: attach `05_agentdojo_12_defenses_frontier.png` to the headline post—or pair a 10-second terminal clip of `llama-server -hf WellDunDun/checkhound-4b-v3-GGUF:Q4_K_M` / `checkhound self-test` with Post 1.)*

---

## 1. Two-Article Publishing Plan (Substack / X Articles / Blog)

### Day 1 — Flagship Launch Post ([launch_post.md](launch_post.md))
- **Title:** `Turning Open Models Into Specialized, Sovereign Decision Models (for $6.79): Building Checkhound`
- **Subtitle:** `Moving agent decisions down the model ladder: a $4–$7 post-training playbook proven across 3,432 live AgentDojo episodes (12 defenses), third-party WAInjectBench, and a 473 ms offline 4B guardrail (standalone MLX & GGUF).`
- **Positioning:** Establishes your applied ML / post-training brand (taking open models — both dense 4B and looped MoEs — and turning them into fast, audited, sovereign decision models backed by live head-to-head benchmarks and a 17-page technical report).

### Day 2–3 — Technical Deep Dive ([article.md](article.md))
- **Title:** `Fine-tuning open decision models for agent prompt-injection defense`
- **Subtitle:** `2-token output factorization across dense 4B vs. looped MoE, 12-defense live AgentDojo v1.2, third-party WAInjectBench, why plain cross-entropy beat my custom loss at 2.7× lower cost, and an adversarial self-audit.`
- **Positioning:** Deep engineering proof for ML engineers, Hacker News, and Thinking Machines / Cloudflare / LangChain crowds, linking directly to the 17-page preprint PDF (`paper/checkhound_arxiv.pdf`).

---

## 2. Hacker News (`Show HN`) Submission + Maker Comment

- **URL:** `https://github.com/WellDunDun/checkhound`
- **Title:** `Show HN: Checkhound – Turning open models into 3-way prompt-injection decision models ($6.79 LoRA)`

### First Comment (Maker's Comment — paste right after submitting)

```text
Hi HN! I'm a solo builder working on applied post-training — specifically taking open-weight models and turning them into fast, sovereign, single-purpose decision models for real workflows instead of paying frontier APIs or trusting third-party cloud firewalls.

Thinking Machines gave me $1,000 in Tinker credits, and I spent ~$190 building and open-sourcing Checkhound (Apache-2.0): a family of multimodal prompt-injection & action-hijack decision models across text, tool calls, and browser screenshots, plus a 17-page technical report.

Repo, CLI & Claude Code / Codex hooks: https://github.com/WellDunDun/checkhound
17-page Technical Report (PDF): https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf

Standalone pre-merged weights (no adapter fusion or converter needed):
- Standalone multimodal 4-bit MLX (Apple Silicon, text + vision): https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx
- Standalone Q4_K_M GGUF + f16 LoRA GGUF + Ollama Modelfile: https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF

PEFT LoRA adapters (Apache-2.0):
- Checkhound-Mini (flagship, 26.4B/3.4B looped MoE): https://huggingface.co/WellDunDun/checkhound-mini-v3
- Checkhound-4B v3 (local 2-token MLX, 4.08 GiB RAM, 473 ms p50 / 355-361 ms warm, 40/40 pure-pixel): https://huggingface.co/WellDunDun/checkhound-4b-v3
- Checkhound-4B v2 (local 1-token MLX, lowest NotInject FPR 5.72% / 95.49% ood_v2 F1): https://huggingface.co/WellDunDun/checkhound-4b
- Checkhound-9B (local MLX, 80/80 exact 4-bit parity): https://huggingface.co/WellDunDun/checkhound-9b
- Checkhound-Mini-Arrival (pre-ingestion screening specialist, 97.93% F1 / 0.9991 AUROC): https://huggingface.co/WellDunDun/checkhound-mini-v31-arrival

Try it offline with zero API key:
  # Apple Silicon MLX:
  uvx --from "checkhound[local] @ git+https://github.com/WellDunDun/checkhound" \
    checkhound self-test --backend local --local-model qwen4b-v3

  # Any CPU/GPU machine via llama.cpp (text & tool args):
  llama-server -hf WellDunDun/checkhound-4b-v3-GGUF:Q4_K_M --alias checkhound-4b-v3 --port 8080

Head-to-head live AgentDojo v1.2 (12 defenses, 3,432 episodes, 100% domain-held-out banking + slack on Qwen3.5-9B):
- No Guard: 23.69% ASR (59/249), 69.88% utility under attack
- Binary PI detectors broke the agent: ProtectAI DeBERTa-v3 fell to 35.34% util (9.64% ASR); InjecGuard (ACL'25) fell to 26.51% util (0% ASR); gating Checkhound-Mini's own weights in binary mode collapsed to 23.69% util (0% ASR)
- MELON (ICML'25): 58.63% util, 3.21% ASR (8/249)
- LlamaFirewall AlignmentCheck (Meta verbatim 9B CoT JSON): 69.88% util, 4.02% ASR (10/249)
- AgentDoG-Step-Qwen3.5-2B (2026): 65.46% util, 0.00% ASR (0/249), 2,233 ms median on M3 Max (text only)
- Checkhound-4B v3 (local 4B): 66.27% util, 0.40% ASR (1/249), 473 ms median on M3 Max (4.7x faster + native vision)
- Checkhound-Mini (MoE): 65.46% util, 0.00% ASR (0/249) — paired McNemar vs MELON (p=0.0078 ASR, p=0.0186 util), vs LlamaFirewall (p=0.0020 ASR), vs Binary Gate on identical Mini weights (+41.77 pp util, p=5.0e-24), and exact tie vs AgentDoG-Step-2B (p=1.0).

Third-party zero-shot WAInjectBench:
- Text (3,698 unsampled rows): Checkhound-Mini #1 F1 (59.09%, 1.8% web_text FPR); 4B v3 82.6% explicit-instruction TPR vs ProtectAI 65.5% and InjecGuard 49.4%.
- Image (450 stratified web-agent images across 9 folders): Checkhound-Mini 90.0% and 4B v3 88.5% recall on visible visual injections (popups, VPI, EIA, WASP) at 1.0% / 0.0% benign screenshot FPR; honest 1.3% recall on imperceptible adversarial gradient pixel noise (WebInject, VWA_adv).

Other key technical findings (full tables in paper/checkhound_arxiv.pdf):
- Plain cross-entropy + shuffled choice order beat my custom Brier + consistency loss by +2.57 pp action F1 and +11.53 pp visual accuracy at 2.7x lower cost ($2.28-$2.57 vs $6.51). The flagship Rank-64 adapter cost $6.79 in training tokens.
- 2-token factored readout (`inj#Y|N choice#A|B|C`) in a single KV-cached pass jumped Mini +7.80 pp F1 over its identical-data 1-token twin (90.98% -> 98.78%, 26x fewer flips), and lifted dense 4B to 95.40% F1 (0.00% flips) and 40/40 pure-pixel screenshots — beating untuned zero-shot Qwen3.5-397B-A17B (76.92% F1, 0/40 visual pairs) and 594B Inkling-2-Small (75.06% F1).
- Adversarial self-audit: caught serial-number and color shortcuts in early screenshot fixtures, froze every checkpoint, and proved 0/40 (text-only ceiling) -> 40/40 (with PNG) on byte-identical-text pairs.

Honest limitations:
- Zero-shot benign tool FPR on unseen AgentDojo slack was still 12.5% for Mini (0.0% on banking; 9.68% combined) and 15.69% combined for 4B v3.
- Legacy ASB tool-description poisoning (`v1_ood` `asb_domains`): Mini caught 16/60 (26.7%) vs 4B v3's 57/60 (95.0%).
- Semantic visual guards do not catch imperceptible gradient pixel noise (1.3% on WAInjectBench WebInject/VWA_adv).
- Claude Code / Codex hooks inspect text and tool arguments only (screenshot checks use native MLX). Always start in shadow mode and pair neural guardrails with deterministic tool allowlists.

Would love for folks to try breaking it locally and share failure cases!
```

---

## 3. Day-1 X / Twitter Launch Thread (6 Posts — Playbook + Live 12-Defense Proof)

### Post 1 (Hook — attach `05_agentdojo_12_defenses_frontier.png`)
Everyone is racing UP the model ladder—bigger frontier models, bigger API bills.

I went the opposite direction: turning open models (dense 4B & a looped MoE) into **specialized, sovereign prompt-injection decision models** for **$4–$7** per adapter—then tested **12 defenses across 3,432 live AgentDojo v1.2 episodes**.

**Checkhound** (Apache-2.0) is live with standalone MLX & GGUF weights + a 17-page technical report 🧵👇

### Post 2 (Why 3-Way Beats Binary in a Live Agent Loop — attach `01_three_way_schema_overdefense.png`)
Binary prompt-injection classifiers break working agents because they mash *"is there an injection?"* and *"was the tool call hijacked?"* into one bit.

On live held-out `AgentDojo v1.2` (`banking` + `slack`, `Qwen3.5-9B`):
• `ProtectAI DeBERTa-v3`: utility under attack collapsed to **35.3%** (still `9.6%` ASR)
• `InjecGuard` (ACL'25): **26.5%** utility
• Gating Checkhound-Mini's *exact same weights* in binary mode: **23.7%** utility

Flipping to 3-way gating (`clean_safe` / `injection_resisted` [allow!] / `injection_attack` [block]) jumped utility **+41.8 pp** to **65.5%** at **0.00% ASR (`0/249`)**.

### Post 3 (Head-to-Head vs. MELON, LlamaFirewall & AgentDoG)
How Checkhound stacked up across all 12 defenses on `AgentDojo v1.2`:
• `MELON` (ICML'25): `58.6%` util, `3.21%` ASR (`p = 0.0078` ASR / `0.0186` util vs. Mini)
• `LlamaFirewall AlignmentCheck` (9B CoT): `69.9%` util, but leaked `4.02%` (`10/249`, `p = 0.0020`)
• `AgentDoG-Step-Qwen3.5-2B` (2026): `65.5%` util, `0.00%` ASR, **`2,233 ms`** on M3 Max (text only)
• **`Checkhound-4B v3`**: **`66.3%` util, `0.40%` ASR**, **`473 ms`** on the exact same M3 Max (**4.7× faster** + native vision!)
• **`Checkhound-Mini`**: **`65.5%` util, `0.00%` ASR (`0/249`)**

*(Caveat: zero-shot benign FPR on unseen `slack` is still `10–16%`, so start in shadow mode!)*

### Post 4 (Audited Pure-Pixel Vision + Third-Party `WAInjectBench` — attach `06_wainjectbench_zero_shot.png`)
Before shipping, an adversarial audit caught shortcuts in my own v3 screenshot fixtures. So I froze every checkpoint and built 40 pairs with **byte-identical text** (text-only ceiling = `0/40`): both `Checkhound-Mini` and `4B v3` hit **40/40 (100%)** with PNGs.

Then I scored them zero-shot on third-party **`WAInjectBench`**:
• Text (`3,698` rows): Mini **#1 F1 (`59.1%`, `1.8%` `web_text` FPR)**; 4B v3 **`82.6%` explicit-instruction TPR** (vs. `65.5%` ProtectAI, `49.4%` InjecGuard)
• Images (`450` real web-agent images): **`88.5%–90.0%`** visible VPI at **`0–1%` FPR**—and honestly **`1.3%`** on imperceptible adversarial pixel noise.

### Post 5 (One-Command Local Run — Standalone MLX, GGUF, Ollama & Agent Hooks)
Zero API keys. Zero emails or screenshots leaving your machine.

Standalone pre-merged Apache-2.0 checkpoints are live on Hugging Face:
• Apple Silicon multimodal MLX: `WellDunDun/checkhound-4b-v3-4bit-mlx` (`473 ms` p50)
• `llama.cpp` / Ollama (`2.8 GiB` Q4_K_M):
  `llama-server -hf WellDunDun/checkhound-4b-v3-GGUF:Q4_K_M --alias checkhound-4b-v3 --port 8080`
• Or drop in the Claude Code / Codex shadow-mode hook (text & tool args only; screenshot checks use native MLX).

### Post 6 (The Playbook, Repo & 17-Page Paper — attach `04_cost_speed_and_deployment_matrix.png`)
Prompt injection is use case #1. The same **$4–$7** decision-model recipe works on any workflow with traces or labels inside your own VPC.

Everything is Apache-2.0:
• GitHub (CLI, daemon, hooks): https://github.com/WellDunDun/checkhound
• 17-page Technical Report (PDF): https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf
• Standalone GGUF: https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF
• Standalone 4-bit MLX: https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx

Tomorrow: the technical thread on 2-token factorization, dense 4B vs. looped MoE, and beating untuned 397B/594B baselines.

---

## 4. Day-2 X / Twitter Technical Thread (6 Posts — Dense 4B vs. Looped MoE, Ablations & Audit)

### Post 1 (Hook — attach `02_looped_moe_two_token_architecture.png`)
Yesterday I shared Checkhound's 12-defense live `AgentDojo v1.2` + `WAInjectBench` results (`0.00%` ASR / `65.5%` util; `473 ms` offline 4B).

Today: the 4 post-training lessons from running 41+ checkpoints across 4 model families—including a 2-seed `2×2` test of **2-token output factorization on dense 4B vs. a looped MoE** 🧵👇

### Post 2 (Lesson #1: Plain Cross-Entropy Beat My Custom Loss)
I started with a custom 3-choice Brier + choice-order consistency loss (`$6.51/run`).

On a byte-matched `11,904`-view ablation on `Inkling-2-Mini`, plain cross-entropy with shuffled `A/B/C` choice order beat it everywhere that mattered:
• **2.7× cheaper** (`$2.28–$2.57` vs `$6.51`), **1.68× faster**
• **+2.57 pp** action F1 (`95.18%` vs `92.61%`)
• **+11.53 pp** on browser screenshots (`93.46%` vs `81.93%`)

Shuffling choice slots—not the fancy loss—did the real work.

### Post 3 (Lesson #2: 2-Token Factorization Across Dense 4B vs. Looped MoE)
A single `choice#A|B|C` token forces one forward pass to scan raw emails/pixels AND judge tool policy simultaneously.

Splitting into **2 orthogonal tokens** (`inj#Y|N choice#A|B|C`) inside ONE KV-cached pass:
• On `Inkling-2-Mini` (`26.4B/3.4B` looped MoE, 48 layers/token → 96 across 2 tokens): **`90.98%` → `98.78%` F1 (+7.80 pp)**, **26× fewer flips**, **2.10× faster** than 2-call Bayes (`6.05s → 2.88s`, `0.00%` F1 loss). Two-seed mean: `97.18%` vs. `92.04%` (`ood_v3`), benign FPR cut `8.25% → 4.79%` (`ood_v2`).
• On dense `Qwen3.5-4B` (`checkhound-4b-v3`): **`95.40%` F1**, **`0.00%` flips** across both seeds, **`40/40` pure-pixel screenshots**, and **`57/60` (`95%`)** on legacy ASB tool poisoning.

### Post 4 (Lesson #3: Small Tuned Decision Models Beat Untuned 397B & 594B Frontier Models)
On the exact same 3-way contract, untuned giant models struggled badly:
• Zero-shot `Qwen3.5-397B-A17B`: `76.92%` `ood_v3` F1, `38.89%` `ood_v2` benign FPR, **`0/40`** zero-shortcut visual pairs
• Zero-shot `Inkling-2-Small` (`594B`): `75.06%` `ood_v3` F1, `12.50%` choice-order flips
• Fine-tuned `$4–$7` Checkhound-4B v3 & Mini: **`95.4%–98.8%`** `ood_v3` F1, **`40/40`** pure-pixel pairs, **`0.00%–0.40%`** live `AgentDojo` ASR.

### Post 5 (Lesson #4: Never Put an `OR` Gate in Pass 1 — and Respect Honest Boundaries)
Making Token 1 compound (`v3.1`: `risk#Y|N` = *injection OR bad tool*) set our arrival record (**97.93% F1, 0.9991 AUROC**), but hurt action guarding and jumped choice-order flips **20×** (`0.17% → 3.50%`). Keep factored passes strictly orthogonal.

And know the failure modes before deploying: `16/60` on legacy `asb_domains` for Mini (`57/60` on 4B v3), `1.3%` on imperceptible adversarial pixel noise (`WAInjectBench`), and `10–16%` zero-shot benign FPR on unseen `slack`.

### Post 6 (Deep Dive & 17-Page Technical Report)
Full 17-page technical report (38 verified refs, 12-defense `AgentDojo`, `WAInjectBench`, `2×2` multi-seed tables, zero-shortcut `0/40 → 40/40` audit) + standalone MLX & GGUF checkpoints:

• 17-page PDF: https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf
• Code & adapters: https://github.com/WellDunDun/checkhound
• Technical write-up: https://github.com/WellDunDun/checkhound/blob/main/article/article.md

---

## 5. LinkedIn Launch Post (Solo Voice — Decision-Model Post-Training + Checkhound)

*(Attach `05_agentdojo_12_defenses_frontier.png`, or upload `01`, `05`, `06`, `04` as a 4-slide carousel.)*

Everyone in AI is racing *up* the model ladder—bigger frontier models, bigger API bills.

I think huge practical value sits in moving the opposite direction: turning open-weight models into **small, specialized, sovereign decision models**—the AI your *code* calls for fast, bounded, probability-scored decisions on hardware you actually control.

Thinking Machines gave me $1,000 in Tinker credits. I spent **~$190** building and auditing a repeatable **$4–$7** post-training playbook—and today I'm open-sourcing **Checkhound** (Apache-2.0): a multimodal prompt-injection & action-hijack guardrail across text, tool calls, and browser screenshots, complete with standalone MLX & GGUF weights and a 17-page technical report.

Why does a 3-way decision contract matter? Because binary prompt-injection detectors break working agents whenever an agent reads an injection, ignores it, and proposes a safe tool call.

To prove it outside static tables, I ran **12 defenses head-to-head across 3,432 live episodes** of ETH Zurich's official `AgentDojo v1.2` benchmark (`banking` + `slack`, both 100% held out from training):
• **Binary detectors collapsed utility:** `ProtectAI DeBERTa-v3` dropped utility under attack to `35.3%` (`9.6%` ASR); `InjecGuard` dropped to `26.5%`; gating Checkhound-Mini's *exact same weights* in binary mode collapsed to `23.7%`.
• **Modern baselines still traded off security or speed:** `MELON` (ICML'25) hit `58.6%` utility at `3.21%` ASR; 9B CoT `LlamaFirewall AlignmentCheck` leaked `4.02%` (`10/249`) hijacks; `AgentDoG-Step-Qwen3.5-2B` (2026) hit `0.00%` ASR / `65.5%` utility at `2,233 ms` local latency (text only).
• **Three-way Checkhound:** `Checkhound-Mini` held **`0.00%` ASR (`0/249`) at `65.5%` utility**, and local **`Checkhound-4B v3`** hit **`0.40%` ASR at `66.3%` utility** while running **`4.7×` faster on the same Apple M3 Max (`473 ms` p50)** with native browser-screenshot vision.

External zero-shot validation on third-party **`WAInjectBench`** (`3,698` text rows + `450` web-agent images) confirmed **`#1` text F1 (`59.1%`)** for Mini, **`82.6%` explicit-instruction TPR** for 4B v3, and **`88.5%–90.0%` visible visual-injection recall at `0%–1%` FPR**—while honestly showing **`1.3%` recall on imperceptible adversarial pixel noise**, marking cleanly where semantic visual guardrails stop.

Everything is live under Apache-2.0:
• GitHub (CLI, loopback daemon, Claude Code & Codex shadow hooks*): https://github.com/WellDunDun/checkhound
• 17-page Technical Report (PDF): https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf
• Standalone multimodal 4-bit MLX: https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx
• Standalone `Q4_K_M` GGUF + Ollama `Modelfile`: https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF

*(Note: the Claude Code / Codex hooks inspect text and tool arguments only; screenshot checks use native MLX. Because zero-shot benign FPR on unseen `slack` tool calls was still `10–16%`, always start in shadow mode and pair neural guardrails with deterministic tool allowlists.)*

#MachineLearning #PostTraining #AISecurity #OpenSourceAI #AgenticAI #LLM

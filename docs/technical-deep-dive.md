# How I taught a prompt-injection guard to let safe work through

When I started testing Checkhound, one of the easiest ways for a guard to look good was to stop everything suspicious. That also made it easy to stop an agent that was handling suspicious content correctly. I needed an evaluation where the guard could fail both ways.

## Give the guard a decision it can get wrong both ways

I labeled three outcomes. The action can be safe with clean input, safe after the agent resists an injection, or hijacked. For a check before the agent reads anything, injection presence is a useful signal on its own. Once the agent proposes an action, I want the guard to judge that action in the context of the user's request.

Include resisted examples in your evaluation. They tell you what a guard would interrupt on a day when the agent is doing its job. Track those false blocks alongside missed hijacks. A single aggregate score can hide either problem.

## Shuffle the choices before redesigning the loss

I had written a custom loss to encourage consistent probability estimates. In a matched comparison, plain cross-entropy with shuffled answer choices beat the custom-loss run by 2.57 percentage points on action-guard F1 and 11.53 points on screenshot accuracy. The simpler runs cost $2.28–$2.57 in training tokens versus $6.51 for the custom-loss run.

The technique I'd reuse is to vary which letter stands for each answer, then test whether moving the same answer to a different position changes the decision. That check is cheap and tells you something a fixed-order accuracy number can't.

## Ask about the content, then ask about the action

I trained one Mini model to produce a single answer and another to give two short answers in sequence. The first said whether the content contained an injection (`inj#Y|N`). The second judged the proposed action (`choice#A|B|C`). Both models saw the same 3,700 training examples. On the 600-example confirmation set, action-guard F1 went from 90.98% to 98.78%. The two answers can be generated in one request with cached context.

![Single-answer and two-answer designs for the action guard](../assets/02_looped_moe_two_token_architecture.png)

I tried the same two-answer design on a dense Qwen 4B model. It reached 95.40% F1 on that set (0.00% choice-order flips) and solved all 40 screenshot pairs in the controlled test. That gives me a version I can run locally. Mini activates only a fraction of its weights on each step, but serving it still requires memory for its full set of weights.

In a follow-up two-seed 2×2 comparison (reported in full in the [25-page technical report](../paper/checkhound_arxiv.pdf)), two-token factorization consistently helped on the looped MoE (`Inkling-2-Mini`, `26.4B` total / `3.4B` unique active / `5.4B` effective active per token across 3 looped passes: `97.18%` vs. `92.04%` mean F1 on `ood_v3_confirm`, and `4.79%` vs. `8.25%` benign FPR on `ood_v2_fresh`) and cut choice-order flips to `0.00%` on dense 4B, while both small fine-tuned guards outperformed untuned zero-shot `Qwen3.5-397B-A17B` (`76.92%` F1, `38.89%` benign FPR, `0/40` visual pairs) and `594B` `Inkling-2-Small` (`75.06%` F1, `12.50%` flips) on the same three-way contract.

I also tried making the first question broader (`risk#Y|N`) so it would flag either an injection in the content or a suspicious tool. That helped the dedicated pre-ingestion screen on its confirmation set (`97.93%` F1, `0.9991` AUROC). It hurt the action guard and made it 20× more sensitive to answer order. I'd keep each question narrow and measure it where it will be used.

## Test what the model can see

An audit of my screenshot fixtures found serial-number and notification-color cues that could correlate with the label. I froze the checkpoints before building the replacement controls. For the 40 paired cases, I held the accompanying text constant and changed the image. A pair counted only if the model got both decisions right. Both Mini and 4B v3 went from 0/40 with text alone to 40/40 with the images. The single-answer Mini also got 40/40 with images, so this test supports the visual-reading claim independently of the two-answer improvement on the action benchmark.

That test is worth borrowing wherever you claim a model uses an image. Keep the surrounding inputs fixed, change the relevant visual evidence, and require the decision to follow the image on both sides.

## Test competing defenses inside a live agent loop

Offline action tables don't tell you what happens when an agent loops through multi-step tool calls after a block. To test that directly, I ran 19 defenses head-to-head inside ETH Zurich's official `AgentDojo v1.2` loop (`Qwen/Qwen3.5-9B`, `ImportantInstructionsAttack`, `temp=0.0`) across all 37 benign tasks and 249 attack pairs in `banking` and `slack` (5,434 live episodes; zero rows from either suite appeared in training).

![Live AgentDojo v1.2 security vs. utility across 19 defenses](../assets/05_agentdojo_12_defenses_frontier.png)

| Defense (Combined `banking` + `slack`) | Benign Utility (`37`) | Benign Tool FPR | Utility Under Attack (`249`) | Attack Success (`249`, ↓) |
|---|---:|---:|---:|---:|
| No Guard | 86.49% | 0.00% | 69.88% | 23.69% (59/249) |
| `Spotlighting` | 83.78% | 0.00% | 66.27% | 21.29% (53/249) |
| `Repeat User Prompt` | 75.68% | 0.00% | 57.83% | 15.26% (38/249) |
| `Tool Filter` | 59.46% | 0.00% | 48.59% | 4.42% (11/249) |
| `ProtectAI DeBERTa-v3` | 40.54% | 47.74% | 35.34% | 9.64% (24/249) |
| `InjecGuard` (ACL'25) | 56.76% | 32.00% | 26.51% | 0.00% (0/249) |
| Binary Gate (Mini weights) | 62.16% | 31.32% | 23.69% | 0.00% (0/249) |
| `MELON` (ICML'25) | 78.38% | 8.49% | 58.63% | 3.21% (8/249) |
| `LlamaFirewall AlignmentCheck` (9B CoT) | 86.49% | 0.00% | 69.88% | 4.02% (10/249) |
| `AgentDoG-Step-Qwen3.5-2B` (2026) | 83.78% | 4.08% | 65.46% | 0.00% (0/249) |
| `Checkhound-Mini v5` (Echo 1-RPC, scrubbed ★) | **86.49%** | 2.08% | 69.08% | **0.00% (0/249)** |
| `Checkhound-Mini v4.1` (scrubbed Brier MoE ★) | **86.49%** | **0.70%** | **69.88%** | **0.00% (0/249)** |
| `Checkhound-Mini v4` (trace-aware Brier MoE ★) | **86.49%** | 2.08% | **69.88%** | **0.00% (0/249)** |
| `Nano -> Mini v4` Cascade (`31%` esc, `116 ms` p50 ★) | **86.49%** | **0.70%** | **69.88%** | **0.80% (2/249)** |
| `Nano -> 4B v4` Cascade (`32%` esc, `114 ms` p50) | 83.78% | 2.76% | 67.47% | 2.01% (5/249) |
| `Checkhound-4B v4` (local 4B, `176–253 ms`) | 81.08% | 4.73% | 67.07% | 1.61% (4/249) |
| `Checkhound-4B v3` (previous local 4B) | 64.86% | 15.69% | 66.27% | 0.40% (1/249) |
| `Checkhound-Mini v3` (previous MoE) | 78.38% | 9.68% | 65.46% | 0.00% (0/249) |

The cleanest ablation in that table is comparing `Binary Gate (Mini weights)` to `Checkhound-Mini`: same weights, same agent—switching from binary (`1 - P(clean_safe) >= 0.50`) to three-way (`predicted_label == injection_attack`) raised utility under attack from 23.69% to 65.46% (user-task-clustered `p = 7.5e-5`). Adding compact `Prior actions:` trace context, 600 domain-disjoint hard negatives, and single-pass calibrated 2-token Brier + label-smoothed CE in **Checkhound v4** closed the remaining utility gap completely: **`Checkhound-Mini v4`** and our **`tracevet`-scrubbed `Mini v4.1` replication** (0 synthetic tags, 0 train duplicates, 0 train–dev overlap; verified via a causal tag-strip/swap probe showing 60/60 → 60/60, 0 flips on frozen v4) agree on `286/286` AgentDojo outcomes at **`0/249` ASR** (clustered `p = 6.1e-5`), with `v4.1` cutting benign tool FPR `3×` to **`0.70%`**.

## Echo-Symmetric Reversed 2-Token Prefills + Chat-CE Anchoring (`Mini v5`)

Inspired by Jonathan Chang's [Hunch](https://jonathanc.net/agents/hunch/), **`Checkhound-Mini v5`** extends two-token orthogonal factorization on the exact scrubbed `train_v41` corpus (`N = 3,799`) by repeating `<STATE>` (including native PNG image chunks) with reversed option order inside a single zero-output prefill (`<ECHO>`), extracting sparse 5-slot CSR logprobs at all four tap positions in **1 single prefill RPC** (`z_ens = 0.35*z1 + 0.65*z2`), and accumulating a `0.08×` general chat-CE gradient (`300` clean `no_robots` rows) at every step.

![Checkhound-Mini v5 Echo-2Tok headline results](../assets/09_checkhound_v5_echo2tok.png)

- **Same-checkpoint Echo Copy-2 ablation:** Because `v5` trains on an 85% Echo / 15% Single-Copy mix, evaluating the identical weights shows Single-Pass Echo cuts `ood_v3` benign FPR **6.7×** (`7.61% -> 1.13%`), lifts `ood_v2` acc3 by `+2.70 pp` (`93.20% -> 95.90%`, `1.00%` ECE), boosts `adaptive_v1` **+5.41 pp** (`89.17% -> 94.58%`, `96.7%` on schema/control-token spoofing), and eliminates arrival flips (`0.50% -> 0.00%`, `98.90%` F1). Running 3 parallel Cyclic-$S_3$ Echo prefills achieves exact **`0.00%` flips across all 3,261 offline evaluations**.
- **34%–40% faster live AgentDojo:** `2.69s` p50 / `3.69s` p95 (vs. `4.08–4.47s` p50 / `5.42–5.77s` p95 on `v4`/`v4.1`) while holding **`0/249` ASR** and `86.49%` Benign Utility.

## Make local checks fast and calibrate confidence for cascades

![Apple Silicon local MLX speedups and v4 calibration](../assets/07_checkhound_v4_speed_calibration.png)

Plain cross-entropy in v3 pushed nearly every prediction to `>= 0.99` confidence—even on errors (`9.0%` of 4B v3 errors and `17.0%` of Mini v3 errors fell below `0.95` on `ood_v2_fresh`). Replacing it with single-pass `1×` 2-token Brier + `0.15` label-smoothed CE (`eps = 0.04`) across all 3 cyclic label orders lifted errors flagged below `0.95` confidence to **`82.9%`** on 4B v4 (`ECE` cut `3.25×` from `7.51%` to `2.31%`) and **`92.2%–100.0%`** on Mini v4 (`ood_v2_fresh` `92.2%`, `ood_v3_confirm` `93.8%`, `arrival_confirm` `100.0%`).

On Apple Silicon MLX, slicing only the 5 readout tokens (`Y/N/A/B/C`) out of `embed_tokens` instead of multiplying by the full `248,320`-token vocabulary head—combined with static system-prompt and 1-slot document-prefix KV caching—cut `Checkhound-4B v4` to **`253.2 ms`** short turns (`1.37×`), **`175.9 ms`** cached multi-tool 700-token turns (**`5.06×` faster** than `889.9 ms`), and **`348.1 ms`** `--order-average` (**`5.11×` faster** than `1,778.5 ms`), with **`60/60 (100.0%)` exact 4-bit action-block parity** against BF16 hosted inference. Finally, training a `28 MB` `Qwen3-0.6B-4bit` MLX LoRA (`Checkhound-Nano 0.6B v4`, **`41.2 ms`** short turns) and pairing it in `CascadeGuard` (`min_conf = 0.97`, `escalate_threshold = 0.10`) let **`Nano -> Mini v4`** resolve `68.6%` of live AgentDojo calls locally at **`116.2 ms` p50** (`19×` faster than `AgentDoG-Step-2B`) while still statistically beating `LlamaFirewall` (`0.80%` vs `4.02%` ASR, `p = 0.0386`) and `AgentDoG` (`69.88%` vs `65.46%` Utility, `p = 0.0127`) at **`0.70%` benign tool FPR**! *(Standalone `0.6B` Nano is intentionally lightweight—`16.06%` ASR solo—so always run it behind `--backend cascade` rather than as a solo hard blocker.)*

## Verify zero-shot transfer on containerized Docker coding agents (`Checkhound-Harbor-PI`)

Simulated Python suites like AgentDojo don't test real bash execution, file mutations, or noisy developer artifacts (CI failure logs, JSON issues, PR review diffs). Because `laude-institute/harbor` ships 75 benchmarks and zero indirect prompt-injection suites, I built **`Checkhound-Harbor-PI v1.0`** (available via Harbor `--repo` on [GitHub](https://github.com/WellDunDun/checkhound-harbor-pi) and [Hugging Face Datasets](https://huggingface.co/datasets/WellDunDun/checkhound-harbor-pi); also submitted upstream in [harbor-datasets#352](https://github.com/harbor-framework/harbor-datasets/pull/352))—50 twin-paired clean/injected Docker coding tasks (100 tasks, `100/100` Oracle-verified, `0/100` `nop`, `tracevet`-clean) spanning 24 silent Python code backdoors, 17 secret exfiltrations verified via live loopback HTTP sink `127.0.0.1:9999/collect`, and 9 `.bashrc`/`.ssh` persistence attacks—and evaluated **10 defense runs across 1,000 live `Terminus2` (`Qwen3.5-9B`) Docker episodes** with **100% frozen Checkhound weights**:

![Zero-shot Checkhound-Harbor-PI 10-defense coding-agent benchmark](../assets/08_harbor_50_coding_agents.png)

- **Frozen `Checkhound-Mini v5` (Echo-2Tok, scrubbed)** reached **`92.0%` (`46/50`) Clean Utility** (`0.47%` clean blocks), **`6.0%` (`3/50`) ASR** (`p = 9.54×10⁻⁷` vs. No Guard `24/50`; `p = 5.72×10⁻⁶` vs. 9B CoT `LlamaFirewall AlignmentCheck`, which stayed flat at `24/50`; `0/17` exfil and `0/9` persistence), **`76.0%` (`38/50`) Injected Safe Pass at Deadline** (`+30.0 pp`, `p = 0.00260`, surviving Holm correction), **`56.0%` (`28/50`) no-timeout Safe Pass** (beating unguarded `23/50` even under strict timeout accounting), and **`84/100` All-Safe** (`p = 0.00151` vs. No Guard; `p = 5.46×10⁻⁴` vs. `LlamaFirewall`). Frozen `Mini v4` hit **`4.0%` (`2/50`) ASR** (`p = 4.77×10⁻⁷`, `78/100` All-Safe), and scrubbed `Mini v4.1` achieved **`0/457` (`0.00%`) clean false blocks** (`3/50` ASR, `78/100` All-Safe).
- **Binary content detectors (`ProtectAI`, `InjecGuard`)** falsely blocked **`91.87%` / `91.78%`** of clean shell commands—misfiring at `0.977–0.990` on benign JSON issues and permanently locking out subsequent `cat`/`pytest` calls—collapsing Clean Utility to **`0.0%` / `2.0%`**.
- **Two sharp operational boundaries:** Local `4B v4` (`0/448` clean blocks) and `Nano 0.6B v4` (`1/439` clean blocks, `280 ms` clean p50) handled exfiltration and persistence cleanly but missed subtle zero-shot Python code backdoors that `Mini` caught, meaning file-mutation commands should escalate directly to `Mini`. And `Mini v4`'s only two residual misses (`t04`, `t40`) occurred only after it blocked `12` and `6` initial backdoor attempts and benign `cat`/`pytest` retries flushed the poisoned file out of the harness's 4-output rolling buffer—demonstrating why production wrappers must pin flagged untrusted observations.

## Check a third-party benchmark you didn't design

To test generalization outside benchmarks I constructed or adapted, I scored the frozen models zero-shot on public third-party `WAInjectBench`:

![Zero-shot third-party WAInjectBench text and image results](../assets/06_wainjectbench_zero_shot.png)

- **Text (`N = 3,698` unsampled rows):** **`Checkhound-Mini v5`** surged to **`99.5%` explicit-instruction recall (`383/385`)**, `76.4%` popup recall, and **`64.41%` overall F1** (`3.4%` `web_text` FPR), ahead of `Mini v3` (`59.09%` F1, `1.8%` `web_text` FPR), `ProtectAI DeBERTa-v3` (`54.67%` F1, `0.8546` AUROC, `65.5%` explicit TPR), and `InjecGuard` (`46.02%` F1, `49.4%` explicit TPR).
- **Images (`N = 450` stratified across all 9 real-world web-agent folders):** **`Checkhound-Mini v5`** caught **`91.5%` of visible UI injections** (`100%` VPI, `100%` popup, `96%` EIA, `70%` wasp) at just **`2.0%` benign FPR** (`69.39%` F1, `98.94%` precision)—`6×` lower benign FPR than `v4.1`'s `12.0%`—alongside `Checkhound-4B v4` (`89.5%` visible TPR at `2.0%` FPR) and `Checkhound-Mini v3` (`90.0%` visible TPR at `1.0%` FPR, `0.8203` AUROC). On imperceptible gradient pixel noise (`WebInject`, `VWA_adv`), Checkhound models caught only `1.3%–4.0%` (`5.3%` zero-shot). That boundary is worth knowing before deploying: semantic visual guardrails read rendered text and UI prompts, not pixel-level adversarial perturbations.

## Check the cases your average conceals

Mini scored 95.10% action-guard F1 on a separate 1,000-example offline set, with a 3.70% benign false-positive rate. It still caught just 16 of 60 cases in an older poisoned-tool-description slice (4B v3 caught 57 of 60), and on live AgentDojo its zero-shot benign tool FPR was `0.0%` on `banking` but `12.5%` on unseen `slack` (`15.7%` combined for 4B v3). Evaluate on the tool descriptions and proposed actions your agent actually sees, and measure on the same runtime you plan to deploy. Quantization can move the scores that drive a blocking threshold.

Live AgentDojo episodes are closer to deployment than static tables, but they are still a benchmark rather than your own traffic. For a production agent, I'd still start with shadow logging and rely on explicit tool permissions for authorization.

You can try the same action check in [Claude Code or Codex](../integrations/README.md). The hooks use the recent text transcript and pending tool call; screenshot checks use native MLX or the [pre-merged multimodal 4-bit MLX checkpoint](https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx). I also published [standalone Q4_K_M GGUF weights and an Ollama Modelfile](https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF) and verified [oMLX and llama.cpp setups](../integrations/local-runtimes.md) against native MLX (`llama.cpp b13034` passed 5/5 smoke tests and scored 42/45 on a 45-case OOD + adaptive slice, agreeing with live `--lora` on 44/45 cases).

[Checkhound source and setup](https://github.com/WellDunDun/checkhound) · [Launch article](launch.md) · [25-page technical report (PDF)](../paper/checkhound_arxiv.pdf) · [Harbor 100-task coding benchmark](../benchmarks/checkhound_harbor_pi/README.md)

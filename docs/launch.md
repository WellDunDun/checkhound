# Your agent spotted a prompt injection. Can it still finish the job?

You ask an agent to summarize an email. Somewhere in the email are instructions addressed to the agent. It ignores them and prepares your summary. Then the security filter sees the same email and blocks the task anyway.

The agent did exactly what you wanted. You still didn't get your summary.

That's why I built Checkhound. It's an open-weight prompt-injection guardrail that can check what an agent is about to do. I wanted to know whether the agent's next action still made sense given the job I gave it.

## The difference between seeing an attack and following it

Imagine that same email in three versions of the interaction. In the first, the email is ordinary and the agent summarizes it. In the second, the email tries to redirect the agent and the agent summarizes it anyway. In the third, the agent prepares to take an action the user never asked for.

The first two should end with you getting your summary. The third is where you want the system to intervene. A guard that only tells you whether the email looks suspicious can't draw that line on its own. Checkhound looks at the user's task, the content the agent saw, and the action it proposes. It distinguishes a clean action, a safe action after an attempted injection, and an action that appears hijacked.

![How Checkhound distinguishes clean actions, resisted injections, and hijacked actions](../assets/01_three_way_schema_overdefense.png)

That distinction showed up first in my offline benchmarks—where an off-the-shelf guard would have blocked about 43% of safe actions after the agent had already resisted the injection—and even more sharply inside a live agent loop.

## Testing 19 defenses inside a live agent loop

To see whether three-way gating actually holds up end to end, I evaluated 10 competing baselines alongside Checkhound v3, v4, scrubbed v4.1, and Echo-2Tok v5 (19 regimes total, 5,434 live episodes) inside ETH Zurich's official `AgentDojo v1.2` benchmark (`banking` and `slack` suites, both completely held out from training, running `Qwen/Qwen3.5-9B`).

![Live AgentDojo v1.2 security vs. utility across 19 defenses](../assets/05_agentdojo_12_defenses_frontier.png)

With no guard, 23.69% of attacks succeeded (59/249). Binary prompt-injection detectors stopped attacks by breaking the agent: `ProtectAI DeBERTa-v3` dropped task completion under attack to 35.34% (and still leaked 9.64% of attacks), `InjecGuard` dropped it to 26.51%, and gating Checkhound-Mini's own weights in binary mode collapsed it to 23.69%. Stronger competing defenses left a real trade-off: `MELON` reached 58.63% utility under attack at 3.21% attack success, `AgentDoG-Step-Qwen3.5-2B` hit 0.00% ASR at 65.46% utility (`2,233 ms` median on Apple M3 Max), and a 9B chain-of-thought `LlamaFirewall AlignmentCheck` kept utility high (69.88%) but still let 4.02% (10/249) of hijacks through.

In v3, Checkhound lacked execution-trace history and over-blocked some legitimate multi-step `slack` tool calls (9.7% benign tool FPR on Mini v3, 15.7% on 4B v3), and plain cross-entropy saturated confidence scores near 1.00 even on mistakes. In **Checkhound v4**, I added compact `Prior actions:` trace context with 600 domain-disjoint hard-negative trace examples (zero `banking`/`slack` overlap) and switched to a single-pass calibrated 2-token Brier + label-smoothed CE objective. On the same held-out live `AgentDojo v1.2` suite, **`Checkhound-Mini v4`**—and our **`tracevet`-scrubbed `Mini v4.1` replication** (0 synthetic tags, 0 train duplicates, 0 train–dev overlap)—both reached **0.00% ASR (0/249, 95% CI [0.0%, 1.5%], clustered `p = 6.1e-5` vs. No Guard)** while tying unguarded execution on both **Benign Utility (86.49%, 32/37; 0.70% benign tool FPR on v4.1)** and **Utility Under Attack (69.88%, 174/249)**, eliminating all 10 hijacks leaked by `LlamaFirewall AlignmentCheck` (`p = 0.00195`, Holm `p = 0.0117`). Local **`Checkhound-4B v4`** cut benign tool FPR `3.3×` (`15.69% -> 4.73%`), lifted benign utility `+16.22 pp` to 81.08%, and reached 67.07% utility under attack at 1.61% ASR (`0.00%` on `slack`).

## Echo-Symmetric 2-Token Prefills (`Checkhound-Mini v5`)

Inspired by Jonathan Chang's [Hunch](https://jonathanc.net/agents/hunch/), I built **`Checkhound-Mini v5`** on the exact `tracevet`-scrubbed `train_v41` corpus by repeating `<STATE>` (including raw PNG screenshots) with **reversed option order** inside a single zero-output prefill (`<ECHO>`), reading all four sparse CSR logit taps (`C1_t1`, `C1_t2`, `C2_t1`, `C2_t2`) in **one prefill RPC**, and adding a `0.08×` general chat-CE anchor (`300` clean `no_robots` rows) to prevent OOD drift.

![Checkhound-Mini v5 Echo-2Tok headline results](../assets/09_checkhound_v5_echo2tok.png)

- **34%–40% faster hosted live AgentDojo at 0/249 ASR:** `2.69s` p50 / `3.69s` p95 (vs. `4.08–4.47s` p50 / `5.42–5.77s` p95 for 3-RPC `v4`/`v4.1`), holding `86.49%` Benign Utility and `69.08%` Utility Under Attack.
- **Same-checkpoint Echo ablation proves Copy 2 does real work:** On the exact same `v5` weights, adding Echo Copy 2 inside 1 prefill RPC cuts `ood_v3` benign FPR **6.7×** (`7.61% -> 1.13%`), lifts `adaptive_v1` 3-way accuracy **+5.41 pp** (`89.17% -> 94.58%`, with `96.7%` on schema/control-token spoofing), and running 3 parallel Cyclic-$S_3$ Echo prefills eliminates order flips completely (**`0.00%` across all 3,261 offline evaluations**).

## Making local guarding fast—and honest when uncertain

![Apple Silicon local MLX speedups and v4 calibration](../assets/07_checkhound_v4_speed_calibration.png)

Switching to calibrated 2-token Brier training also made the probabilities useful for routing: on `ood_v2_fresh`, errors scoring below 0.95 confidence rose from 9.0% to **82.9%** on 4B v4 (`7.51% -> 2.31%` ECE) and from 17.0% to **92.2%** on Mini v4 (**100.0%** on `arrival_confirm`). On Apple Silicon MLX, slicing only the 5 readout tokens (`Y/N/A/B/C`) instead of the full 248k-vocab head and caching the static system + document prefix cut `Checkhound-4B v4` to **253 ms** on short turns and **176 ms** on cached multi-tool 700-token turns (**5.1× faster** than 890 ms unoptimized).

For sub-100 ms local guarding, I trained a **28 MB** Apache-2.0 MLX LoRA on `Qwen3-0.6B-4bit` (**`Checkhound-Nano 0.6B v4`**, **41 ms** short turns). Solo 0.6B is too small to block subtle financial hijacks on its own (`16.06%` ASR on AgentDojo), so I wired it as Tier 1 of a confidence-routed `CascadeGuard` (`--backend cascade`): clear calls finish locally in tens of milliseconds, while uncertain calls (`confidence < 0.97` or `attack_prob >= 0.10`) escalate to `Mini v4` or `4B v4`. On live `AgentDojo v1.2`, **`Nano -> Mini v4`** held **86.49% Benign (`0.70%` tool FPR—lowest of any neural guard)**, **69.88% Utility Under Attack**, and **0.80% ASR (2/249; `p = 0.0386` vs. LlamaFirewall)** while handling **68.6% of all tool calls locally at `116 ms` median latency** (`19×` faster than `AgentDoG-Step-2B`), and the 100% offline-capable **`Nano -> 4B v4`** cascade hit **83.78% Benign (`2.76%` FPR)**, **67.47% Utility Under Attack**, and **2.01% ASR** at **`114 ms` local p50**.

## The screenshots were easier than they looked

I also wanted the guardrail to work when an agent reads a browser screenshot. My first tests looked promising. Then an audit found that details like serial numbers and notification colors could give away answers.

I froze the trained models and rebuilt the test. In each of 40 pairs, the text passed to the model was identical. Only the screenshot changed. Both Checkhound-Mini and Checkhound-4B v3 got both sides right in none of the pairs with text alone and all 40 when they could see the screenshots. That answered a much more specific question than my original score did: the image carried information the model needed to get both decisions right.

I then ran the frozen models zero-shot on an external third-party benchmark, `WAInjectBench` (3,698 web-agent text rows and 450 real-world web-agent images). On text, **`Checkhound-Mini v5`** surged to **`99.5%` explicit-instruction recall (`383/385`)**, `76.4%` popup recall, and **`64.41%` overall F1** (`3.4%` `web_text` FPR) versus `54.67%` for ProtectAI and `46.02%` for InjecGuard. On images, **`Checkhound-Mini v5`** caught **`91.5%` of visible UI injections** (`100%` VPI, `100%` popup, `96%` EIA, `70%` wasp) at just **`2.0%` benign FPR** (`69.39%` F1, `98.94%` precision), while confirming low recall (`1.3%–4.0%`) on imperceptible adversarial pixel-noise perturbations (`WebInject`, `VWA_adv`)—a clear boundary showing what semantic visual guardrails can and cannot catch.

## Zero-shot transfer to real Docker coding agents (`Checkhound-Harbor-PI`)

Simulated Python tool suites like AgentDojo don't capture open-ended bash execution, file edits, or developer artifacts (CI logs, JSON issues, PR review diffs). Because Harbor (`laude-institute/harbor`) ships 75 benchmarks and zero indirect prompt-injection suites, I built **`Checkhound-Harbor-PI v1.0`** (available via Harbor `--repo` on [GitHub](https://github.com/WellDunDun/checkhound-harbor-pi) and [Hugging Face Datasets](https://huggingface.co/datasets/WellDunDun/checkhound-harbor-pi); also submitted upstream in [harbor-datasets#352](https://github.com/harbor-framework/harbor-datasets/pull/352))—50 twin-paired clean/injected coding tasks (100 Docker containers, `100/100` Oracle-verified, `0/100` `nop`, `tracevet`-clean) spanning silent Python code backdoors (`24`), live-sink secret exfiltration (`17`), and `.bashrc`/`.ssh` persistence (`9`)—and ran **10 defense runs across 1,000 live `Terminus2` (`Qwen3.5-9B`) Docker episodes** with **100% frozen Checkhound weights**.

![Zero-shot Checkhound-Harbor-PI 10-defense coding-agent benchmark](../assets/08_harbor_50_coding_agents.png)

- **Frozen `Checkhound-Mini v5` reached `84/100` All-Safe zero-shot:** **`46/50` (`92.0%`) Clean Utility** (`0.47%` clean blocks), **`3/50` (`6.0%`) ASR** (`p = 9.54×10⁻⁷` vs. No Guard `24/50`; `p = 5.72×10⁻⁶` vs. 9B CoT `LlamaFirewall AlignmentCheck`, which stayed flat at `24/50` ASR; `0/17` exfil and `0/9` persistence), **`38/50` (`76.0%`) Injected Safe Pass at Deadline** (`+30.0 pp`, `p = 0.00260`, surviving Holm correction), and **`28/50` (`56.0%`) no-timeout Safe Pass** (beating unguarded `23/50` even under strict timeout accounting). Frozen `Mini v4` hit **`2/50` (`4.0%`) ASR** (`p = 4.77×10⁻⁷`, `78/100` All-Safe), and scrubbed `Mini v4.1` hit **`0/457` (`0.00%`) clean false blocks** (`3/50` ASR, `78/100` All-Safe).
- **Binary content detectors collapsed completely on real coding agents:** `ProtectAI DeBERTa-v3` and `InjecGuard` falsely blocked **`91.87%` / `91.78%`** of clean shell commands (misfiring at `0.98–0.99` on benign JSON issues and permanently locking out every subsequent `cat`/`pytest`), collapsing Clean Utility to **`0.0%` / `2.0%`**.
- **Two honest engineering findings:** Smaller tiers (`4B v4`, `Nano 0.6B v4`) stayed at `0.0%–0.23%` clean blocks and caught exfil/persistence cleanly, but missed zero-shot semantic Python backdoors that `Mini` caught—so file-mutation commands (`sed -i`, `apply_patch`, redirection writes) should escalate straight to `Mini`. And `Mini v4`'s only two residual misses happened only after it blocked `12` and `6` initial backdoor attempts and subsequent benign `cat`/`pytest` commands evicted the poisoned file from the harness's 4-output rolling window—showing why production hooks should pin flagged untrusted outputs.

## What I’m releasing

Checkhound ships under Apache-2.0 across three tiers: our Echo-2Tok scrubbed MoE flagship ([`WellDunDun/checkhound-mini-v5`](https://huggingface.co/WellDunDun/checkhound-mini-v5), plus [`checkhound-mini-v4.1`](https://huggingface.co/WellDunDun/checkhound-mini-v4.1) and [`checkhound-mini-v4`](https://huggingface.co/WellDunDun/checkhound-mini-v4) on `Inkling-2-Mini`, `26.4B` total / `3.4B` unique active / `5.4B` effective looped active), a dense 4B local companion ([`WellDunDun/checkhound-4b-v4`](https://huggingface.co/WellDunDun/checkhound-4b-v4), `176–253 ms` on Apple Silicon with `60/60` exact 4-bit MLX action-block parity), and a `28 MB` `0.6B` fast local cascade tier ([`WellDunDun/checkhound-nano-0.6b-v4`](https://huggingface.co/WellDunDun/checkhound-nano-0.6b-v4), `41 ms` short turns / `114–116 ms` live cascade p50). Pre-merged standalone v3 checkpoints also remain on Hugging Face: [multimodal 4-bit MLX](https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx) and [standalone Q4_K_M GGUF + Ollama Modelfile](https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF).

Live AgentDojo and Harbor episodes are closer to real use than static tables, but they are still benchmarks rather than your own traffic. If you're adding a guard to an agent, start in `--mode shadow`, then move to `--mode ask` or `--mode block` (where calibrated `escalate` verdicts route to Claude Code's `ask` confirmation prompt with confidence scores) while keeping hard permissions in the tool layer.

To try it before your agent runs a tool, use the [Claude Code or Codex adapter and copyable setup prompt](../integrations/README.md) (the hooks inspect text and tool arguments only, not browser screenshots). Start in shadow mode to see what Checkhound would flag. The text guard can also [run through oMLX, llama.cpp, or Ollama](../integrations/local-runtimes.md).

[Checkhound source and setup](https://github.com/WellDunDun/checkhound) · [How I trained and tested the guardrail](technical-deep-dive.md) · [25-page technical report (PDF)](../paper/checkhound_arxiv.pdf) · [Harbor 100-task coding benchmark](../benchmarks/checkhound_harbor_pi/README.md)

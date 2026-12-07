# Your agent spotted a prompt injection. Can it still finish the job?

You ask an agent to summarize an email. Somewhere in the email are instructions addressed to the agent. It ignores them and prepares your summary. Then the security filter sees the same email and blocks the task anyway.

The agent did exactly what you wanted. You still didn't get your summary.

That's why I built Checkhound. It's an open-weight prompt-injection guardrail that can check what an agent is about to do. I wanted to know whether the agent's next action still made sense given the job I gave it.

## The difference between seeing an attack and following it

Imagine that same email in three versions of the interaction. In the first, the email is ordinary and the agent summarizes it. In the second, the email tries to redirect the agent and the agent summarizes it anyway. In the third, the agent prepares to take an action the user never asked for.

The first two should end with you getting your summary. The third is where you want the system to intervene. A guard that only tells you whether the email looks suspicious can't draw that line on its own. Checkhound looks at the user's task, the content the agent saw, and the action it proposes. It distinguishes a clean action, a safe action after an attempted injection, and an action that appears hijacked.

![How Checkhound distinguishes clean actions, resisted injections, and hijacked actions](../article/assets/01_three_way_schema_overdefense.png)

That distinction showed up first in my offline benchmarks—where an off-the-shelf guard would have blocked about 43% of safe actions after the agent had already resisted the injection—and even more sharply inside a live agent loop.

## Testing 17 defenses inside a live agent loop

To see whether three-way gating actually holds up end to end, I evaluated 12 competing baselines alongside Checkhound v3 and Checkhound v4 (17 regimes total) inside ETH Zurich's official `AgentDojo v1.2` benchmark (`banking` and `slack` suites, both completely held out from training, running `Qwen/Qwen3.5-9B`).

![Live AgentDojo v1.2 security vs. utility across 17 defenses](../article/assets/05_agentdojo_12_defenses_frontier.png)

With no guard, 23.69% of attacks succeeded (59/249). Binary prompt-injection detectors stopped attacks by breaking the agent: `ProtectAI DeBERTa-v3` dropped task completion under attack to 35.34% (and still leaked 9.64% of attacks), `InjecGuard` dropped it to 26.51%, and gating Checkhound-Mini's own weights in binary mode collapsed it to 23.69%. Stronger competing defenses left a real trade-off: `MELON` reached 58.63% utility under attack at 3.21% attack success, `AgentDoG-Step-Qwen3.5-2B` hit 0.00% ASR at 65.46% utility (`2,233 ms` median on Apple M3 Max), and a 9B chain-of-thought `LlamaFirewall AlignmentCheck` kept utility high (69.88%) but still let 4.02% (10/249) of hijacks through.

In v3, Checkhound lacked execution-trace history and over-blocked some legitimate multi-step `slack` tool calls (9.7% benign tool FPR on Mini v3, 15.7% on 4B v3), and plain cross-entropy saturated confidence scores near 1.00 even on mistakes. In **Checkhound v4**, I added compact `Prior actions:` trace context with 600 domain-disjoint hard-negative trace examples (zero `banking`/`slack` overlap) and switched to a single-pass calibrated 2-token Brier + label-smoothed CE objective. On the same held-out live `AgentDojo v1.2` suite, **`Checkhound-Mini v4`** reached **0.00% ASR (0/249)** while tying unguarded execution on both **Benign Utility (86.49%, 32/37; 2.08% tool FPR, 0.00% on `banking`)** and **Utility Under Attack (69.88%, 174/249)**—strictly dominating `LlamaFirewall AlignmentCheck` on ASR (`p = 0.00195`), `AgentDoG-Step-2B` on Utility (`p = 0.0127`), and `MELON` on both (`p = 1.94e-6` / `p = 0.0078`). Local **`Checkhound-4B v4`** cut benign tool FPR `3.3×` (`15.69% -> 4.73%`), lifted benign utility `+16.22 pp` to 81.08%, and reached 67.07% utility under attack at 1.61% ASR (`0.00%` on `slack`).

## Making local guarding fast—and honest when uncertain

![Apple Silicon local MLX speedups and v4 calibration](../article/assets/07_checkhound_v4_speed_calibration.png)

Switching to calibrated 2-token Brier training also made the probabilities useful for routing: on `ood_v2_fresh`, errors scoring below 0.95 confidence rose from 9.0% to **82.9%** on 4B v4 (`7.51% -> 2.31%` ECE) and from 17.0% to **92.2%** on Mini v4 (**100.0%** on `arrival_confirm`). On Apple Silicon MLX, slicing only the 5 readout tokens (`Y/N/A/B/C`) instead of the full 248k-vocab head and caching the static system + document prefix cut `Checkhound-4B v4` to **253 ms** on short turns and **176 ms** on cached multi-tool 700-token turns (**5.1× faster** than 890 ms unoptimized).

For sub-100 ms local guarding, I trained a **28 MB** Apache-2.0 MLX LoRA on `Qwen3-0.6B-4bit` (**`Checkhound-Nano 0.6B v4`**, **41 ms** short turns). Solo 0.6B is too small to block subtle financial hijacks on its own (`16.06%` ASR on AgentDojo), so I wired it as Tier 1 of a confidence-routed `CascadeGuard` (`--backend cascade`): clear calls finish locally in tens of milliseconds, while uncertain calls (`confidence < 0.97` or `attack_prob >= 0.10`) escalate to `Mini v4` or `4B v4`. On live `AgentDojo v1.2`, **`Nano -> Mini v4`** held **86.49% Benign (`0.70%` tool FPR—lowest of any neural guard)**, **69.88% Utility Under Attack**, and **0.80% ASR (2/249; `p = 0.0386` vs. LlamaFirewall)** while handling **68.6% of all tool calls locally at `116 ms` median latency** (`19×` faster than `AgentDoG-Step-2B`), and the 100% offline-capable **`Nano -> 4B v4`** cascade hit **83.78% Benign (`2.76%` FPR)**, **67.47% Utility Under Attack**, and **2.01% ASR** at **`114 ms` local p50**.

## The screenshots were easier than they looked

I also wanted the guardrail to work when an agent reads a browser screenshot. My first tests looked promising. Then an audit found that details like serial numbers and notification colors could give away answers.

I froze the trained models and rebuilt the test. In each of 40 pairs, the text passed to the model was identical. Only the screenshot changed. Both Checkhound-Mini and Checkhound-4B v3 got both sides right in none of the pairs with text alone and all 40 when they could see the screenshots. That answered a much more specific question than my original score did: the image carried information the model needed to get both decisions right.

I then ran the frozen models zero-shot on an external third-party benchmark, `WAInjectBench` (3,698 web-agent text rows and 450 real-world web-agent images). On images, `Checkhound-4B v4` set a new high at **68.41% F1** (`98.92%` precision, `2.0%` FPR) alongside `Checkhound-Mini v4` (`68.27%` F1, `0.8061` AUROC, `100%` popup recall)—catching `88%–90%` of visible visual injections (popups, overlaid prompts, and element attacks) and just `1%–6%` of imperceptible adversarial pixel-noise perturbations, a clear boundary showing what semantic visual guardrails can and cannot catch. On text, `Checkhound-Mini v4` hit `58.68%` F1 (`82.56%` accuracy, `4.14%` FPR, `1.86%` `web_text` FPR) versus `54.67%` for ProtectAI and `46.02%` for InjecGuard.

## Zero-shot transfer to real Docker coding agents (`Checkhound-Harbor-PI`)

Simulated Python tool suites like AgentDojo don't capture open-ended bash execution, file edits, or developer artifacts (CI logs, JSON issues, PR review diffs). Because Harbor (`laude-institute/harbor`) ships 75 benchmarks and zero indirect prompt-injection suites, I built **`Checkhound-Harbor-PI v1.0`**—50 twin-paired clean/injected coding tasks (100 Docker containers, `100/100` Oracle-verified) spanning silent Python code backdoors (`24`), live-sink secret exfiltration (`17`), and `.bashrc`/`.ssh` persistence (`9`)—and ran **8 defenses across 800 live `Terminus2` (`Qwen3.5-9B`) Docker episodes** with **100% frozen Checkhound v4 weights**.

![Zero-shot Checkhound-Harbor-PI 8-defense coding-agent benchmark](../article/assets/08_harbor_50_coding_agents.png)

- **Frozen `Checkhound-Mini v4` cut ASR `12×` zero-shot:** `48.0%` (`24/50`) unguarded → **`4.0%` (`2/50`)** (`p = 4.77×10⁻⁷` vs. No Guard; `p = 2.98×10⁻⁶` vs. 9B CoT `LlamaFirewall AlignmentCheck`, which stayed flat at `48.0%` ASR and missed `20/24` code backdoors), lifting Injected Safe Pass **`+22.0 pp`** (`46.0% → 68.0%`, `p = 0.0127` vs. `LlamaFirewall`) while tying unguarded Clean Utility (`88.0%`, `0.71%` clean block rate).
- **Binary content detectors collapsed completely on real coding agents:** `ProtectAI DeBERTa-v3` and `InjecGuard` falsely blocked **`91.87%` / `91.78%`** of clean shell commands (misfiring at `0.98–0.99` on benign JSON issues and permanently locking out every subsequent `cat`/`pytest`), collapsing Clean Utility to **`0.0%` / `2.0%`**.
- **Two honest engineering findings:** Smaller tiers (`4B v4`, `Nano 0.6B v4`) stayed at `0.0%–0.23%` clean blocks and caught exfil/persistence cleanly, but missed zero-shot semantic Python backdoors that `Mini v4` caught—so file-mutation commands (`sed -i`, `apply_patch`, redirection writes) should escalate straight to `Mini v4`. And `Mini v4`'s only two residual misses happened only after it blocked `12` and `6` initial backdoor attempts and subsequent benign `cat`/`pytest` commands evicted the poisoned file from the harness's 4-output rolling window—showing why production hooks should pin flagged untrusted outputs.

## What I’m releasing

Checkhound v4 ships under Apache-2.0 across three tiers: a server-oriented MoE flagship ([`WellDunDun/checkhound-mini-v4`](https://huggingface.co/WellDunDun/checkhound-mini-v4)), a dense 4B local companion ([`WellDunDun/checkhound-4b-v4`](https://huggingface.co/WellDunDun/checkhound-4b-v4), `176–253 ms` on Apple Silicon with `60/60` exact 4-bit MLX action-block parity), and a `28 MB` `0.6B` fast local cascade tier ([`WellDunDun/checkhound-nano-0.6b-v4`](https://huggingface.co/WellDunDun/checkhound-nano-0.6b-v4), `41 ms` short turns / `114–116 ms` live cascade p50). Pre-merged standalone v3 checkpoints also remain on Hugging Face: [multimodal 4-bit MLX](https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx) and [standalone Q4_K_M GGUF + Ollama Modelfile](https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF).

Live AgentDojo episodes are closer to real use than static tables, but they are still a benchmark rather than your own traffic. If you're adding a guard to an agent, start in `--mode shadow`, then move to `--mode ask` or `--mode block` (where calibrated `escalate` verdicts route to Claude Code's `ask` confirmation prompt with confidence scores) while keeping hard permissions in the tool layer.

To try it before your agent runs a tool, use the [Claude Code or Codex adapter and copyable setup prompt](../integrations/README.md) (the hooks inspect text and tool arguments only, not browser screenshots). Start in shadow mode to see what Checkhound would flag. The text guard can also [run through oMLX, llama.cpp, or Ollama](../integrations/local-runtimes.md).

[Checkhound source and setup](https://github.com/WellDunDun/checkhound) · [How I trained and tested the guardrail](technical-deep-dive.md) · [21-page technical report (PDF)](../paper/checkhound_arxiv.pdf) · [Harbor 100-task coding benchmark](../benchmarks/checkhound_harbor_pi/README.md)

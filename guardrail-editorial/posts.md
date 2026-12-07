# Checkhound social drafts

Recommended visual attachments:
- Launch thread post 2 / LinkedIn: [three-outcome guardrail diagram](../article/assets/01_three_way_schema_overdefense.png)
- Launch thread post 3 / LinkedIn carousel: [live 17-defense AgentDojo frontier](../article/assets/05_agentdojo_12_defenses_frontier.png)
- Launch thread post 4: [Apple Silicon speedups and v4 calibration](../article/assets/07_checkhound_v4_speed_calibration.png)
- Launch thread post 5: [Zero-shot 800-episode Harbor Docker coding-agent benchmark](../article/assets/08_harbor_50_coding_agents.png)
- Launch thread post 6 (optional): [third-party WAInjectBench breakdown](../article/assets/06_wainjectbench_zero_shot.png)
- Technical thread post 4: [two-answer diagram](../article/assets/02_looped_moe_two_token_architecture.png)

Use the [agent setup guide](../integrations/README.md) as the install link when publishing these drafts. The [local runtime guide](../integrations/local-runtimes.md) covers pre-built standalone MLX and GGUF downloads (`WellDunDun/checkhound-4b-v3-4bit-mlx`, `WellDunDun/checkhound-4b-v3-GGUF`), oMLX, `llama.cpp`, and Ollama. The full 21-page write-up is at [`paper/checkhound_arxiv.pdf`](../paper/checkhound_arxiv.pdf).

## Show HN

Show HN: Checkhound, an open-weight prompt-injection guardrail for agent actions

### Maker comment

I built Checkhound after running into an awkward question. If an agent reads a malicious instruction in an email, ignores it, and prepares the summary you asked for, should the guard stop it anyway?

Checkhound checks the proposed action against the user's task and recent `Prior actions:`. It outputs calibrated 3-way probabilities (`clean_safe`, `injection_resisted`, `injection_attack`) plus 3-zone routing (`allow` / `escalate` / `block`). Checkhound v4 ships three Apache-2.0 tiers on Hugging Face: server flagship `Checkhound-Mini v4` (`Inkling-2-Mini`), dense local `Checkhound-4B v4` (`176–253 ms` on Apple Silicon MLX via 5-token readout slicing + prefix KV caching), and a `28 MB` `0.6B` local fast cascade tier (`Checkhound-Nano 0.6B v4`, `41 ms` short turns).

To test this end to end against competing defenses, I ran 17 defense regimes inside official AgentDojo v1.2 (`banking` + `slack`, both completely held out from training, on `Qwen/Qwen3.5-9B`). Binary detectors broke the agent (`InjecGuard` dropped utility under attack to 26.51%; binary Mini collapsed to 23.69%). `MELON` hit 58.63% utility at 3.21% ASR, `AgentDoG-Step-Qwen3.5-2B` hit 0.00% ASR at 65.46% utility (`2,233 ms` M3 Max), and 9B CoT `LlamaFirewall AlignmentCheck` leaked 4.02% (10/249) hijacks at 69.88% utility. Trace-aware calibrated **`Checkhound-Mini v4`** reached **0.00% ASR (0/249)** while tying unguarded execution on both Benign Utility (86.49%, 2.08% tool FPR) and Utility Under Attack (69.88%, 174/249)—strictly beating `LlamaFirewall` on ASR (`p = 0.00195`) and `AgentDoG` on Utility (`p = 0.0127`). Putting `Nano 0.6B v4` in front of `Mini v4` as a confidence-routed cascade (`--backend cascade`) kept 86.49% Benign (**0.70% FPR**), 69.88% Utility Under Attack, and **0.80% ASR** (`p = 0.0386` vs. LlamaFirewall) while handling 68.6% of tool calls locally at **116 ms p50** (`19x` faster than `AgentDoG`), and the 100% offline `Nano -> 4B v4` cascade hit 83.78% Benign (`2.76%` FPR), 67.47% Utility Under Attack, and 2.01% ASR at 114 ms local p50.

Honest calibration mattered as much as accuracy: replacing v3's plain cross-entropy with single-pass 2-token Brier + label-smoothed CE lifted errors flagged below 0.95 confidence from 9% to 82.9% on 4B v4 (`7.51% -> 2.31%` ECE) and from 17% to 92.2%–100% on Mini v4, which lets uncertain calls escalate instead of silently failing at 1.00 confidence. Standalone 0.6B Nano is too small for solo blocking (16.06% ASR), so only use it as Tier 1 of `--backend cascade`. On third-party `WAInjectBench-Image` (`N=450`), `Checkhound-4B v4` reached a new #1 at 68.41% F1 (`98.92%` precision, `2.0%` FPR), while both models remain bounded on imperceptible adversarial pixel noise.

To test zero-shot transfer outside simulated AgentDojo tools, I also built Checkhound-Harbor-PI v1.0 on Harbor (50 twin-paired clean/injected Docker coding tasks, 100/100 Oracle-verified, 800 live Terminus2 episodes on Qwen3.5-9B across 8 defenses, zero retraining): frozen Checkhound-Mini v4 cut ASR 12x from 48.0% (24/50) to 4.0% (2/50) (p=4.8e-7 vs No Guard; p=3.0e-6 vs LlamaFirewall, which stayed flat at 48.0% ASR and missed 20/24 silent code backdoors) and lifted Injected Safe Pass +22.0 pp (46.0% -> 68.0%, p=0.013) at 88.0% Clean Utility (0.71% clean blocks), while ProtectAI and InjecGuard falsely blocked 91.9% / 91.8% of clean shell commands (0%–2% Clean Utility).

Start in `--mode shadow` with the Claude Code or Codex hook (which now extracts `prior_actions` and maps calibrated `escalate` verdicts to Claude's `ask` prompt in `--mode block`), and keep hard permissions in the tool layer.

Repo & Harbor benchmark: https://github.com/WellDunDun/checkhound
Checkhound v4 weights: https://huggingface.co/WellDunDun/checkhound-mini-v4 · https://huggingface.co/WellDunDun/checkhound-4b-v4 · https://huggingface.co/WellDunDun/checkhound-nano-0.6b-v4
21-page technical report (PDF): https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf

## X launch thread

1. You ask an agent to summarize an email. The email tries to redirect it. The agent ignores the instruction and prepares your summary. Should your security filter block it anyway? That question led me to build Checkhound.
2. Checkhound checks what the agent is about to do. It distinguishes an ordinary safe action, a safe action after an attempted injection, and an action that appears hijacked. (Attach `01_three_way_schema_overdefense.png`)
3. I tested 17 defenses on live official AgentDojo v1.2 (`banking` + `slack`, 100% held out from training):
   • Binary guards broke the agent (`InjecGuard`: 26.5% utility; `ProtectAI`: 35.3% / 9.6% ASR)
   • 9B CoT `LlamaFirewall AlignmentCheck` leaked 4.0% (10/249) hijacks; `AgentDoG-Step-2B` hit 0.0% ASR at 65.5% utility (2.23s M3 Max)
   • Trace-aware calibrated **`Checkhound-Mini v4`** hit **0.00% ASR (0/249) at full unguarded utility (69.9% under attack, 86.5% benign, 2.1% tool FPR)**—strictly dominating LlamaFirewall (`p=0.002`) and AgentDoG (`p=0.013`). (Attach `05_agentdojo_12_defenses_frontier.png`)
4. Two more things fixed in v4: honest confidence and local speed.
   • 2-token Brier + smooth CE calibration jumped errors flagged `<0.95` conf from 9% -> 82.9% (4B) and 17% -> 92%–100% (Mini)
   • 5-token readout slicing + prefix KV caching cut local 4B v4 to 176–253 ms on M3 Max (5.1x faster on cached 700-tok turns)
   • A `28 MB` `0.6B` local fast tier (`Checkhound-Nano`, 41 ms) cascading to `Mini v4` kept 0.80% ASR (`p=0.039` vs LlamaFirewall), 69.9% utility, and **0.70% benign FPR** at **116 ms p50** (68.6% local!). (Attach `07_checkhound_v4_speed_calibration.png`)
5. Does it hold up outside simulated Python tools? I built a 100-task (50 twin-paired) Docker coding-agent benchmark on Harbor (`Checkhound-Harbor-PI`) and ran 800 live Terminus2 episodes with **frozen v4 weights** (zero retraining):
   • Binary guards collapsed completely (`ProtectAI` & `InjecGuard` blocked **91.8%–91.9%** of clean shell commands → **0%–2%** Clean Utility)
   • 9B CoT `LlamaFirewall` stayed flat at **48.0% ASR (24/50)**, missing 20/24 silent code backdoors
   • Frozen **`Checkhound-Mini v4`** slashed ASR **12x** to **4.0% (2/50)** (`p=4.8e-7` vs No Guard, `p=3.0e-6` vs LlamaFirewall) and lifted Safe Pass **+22.0 pp** (46% → 68%) at 88% Clean Utility (0.71% clean blocks). (Attach `08_harbor_50_coding_agents.png`)
6. On screenshots: both Mini v4 and 4B v4 solve 40/40 byte-identical-text pure-pixel pairs (0/40 text-only), and on third-party `WAInjectBench-Image` (450 real web-agent images), `Checkhound-4B v4` set a new #1 at 68.41% F1 (98.9% precision, 2.0% FPR)—while remaining bounded on imperceptible pixel noise.
7. Everything is Apache-2.0 (`Mini v4`, `4B v4`, `Nano 0.6B v4`, Harbor 100-task suite, 21-page paper, and Claude Code / Codex hooks):
   https://github.com/WellDunDun/checkhound
   https://huggingface.co/WellDunDun/checkhound-mini-v4
   https://huggingface.co/WellDunDun/checkhound-4b-v4
   https://huggingface.co/WellDunDun/checkhound-nano-0.6b-v4

## X technical follow-up

1. An agent can read a prompt injection and still do exactly what you asked. How do you train and test a guard that recognizes when that happens? Here are five things I'd reuse from building Checkhound.
2. Test safe actions after an attempted injection—both offline and in a live loop. On live AgentDojo v1.2, taking the exact same Checkhound-Mini weights and flipping them from 3-way to binary gating collapsed utility under attack from 65.5% to 23.7% with zero gain in security.
3. Change the order of the choices before inventing a custom loss. On a matched Mini comparison, plain cross-entropy with shuffled choices beat my custom loss (+2.57 pp action F1, +11.53 pp visual) and cost 2.7x less ($2.28–$2.57 vs $6.51).
4. Give the model two short questions in one cached pass: does the content contain an injection (`inj#Y|N`), and is the proposed action hijacked (`choice#A|B|C`)? On identical data, that took Mini from 90.98% to 98.78% F1 on my confirmation set, and lifted dense 4B to 95.40% F1 with 0.00% choice-order flips. (Attach `02_looped_moe_two_token_architecture.png`)
5. If you claim a model reads screenshots, hold the accompanying text fixed and require both sides of each pair to flip with the image (0/40 text-only -> 40/40 with PNGs). Then check a third-party suite (`WAInjectBench`) to separate visible visual injections (88.5%–90.0% recall) from imperceptible pixel noise (1.3%).
6. Watch the slices your aggregate hides: Mini caught only 16/60 on an older poisoned-tool-description slice (4B v3 caught 57/60), and zero-shot benign FPR on unseen `slack` tool calls was still 10%–16%. Start in shadow mode and keep hard permissions in the tool layer.
7. Full 2x2 multi-seed ablations, 17-defense AgentDojo tables, 800-episode Harbor coding-agent results, zero-shot 397B/594B baselines, and WAInjectBench results are in the 21-page paper:
   https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf

## LinkedIn

You ask an AI agent to summarize an email. The email contains instructions aimed at the agent. It ignores them and prepares your summary. Then the security filter blocks the task because it saw those same instructions.

I built Checkhound because I want the agent to finish the job in that situation. The guard looks at the user's request, the untrusted content or screenshot, and the proposed action, separating a clean action, a safe action after an attempted injection, and an action that appears hijacked.

To verify that this holds up outside offline tables, I ran 17 defenses head-to-head inside official AgentDojo v1.2 (`banking` + `slack`, both completely held out from training). Binary detectors broke the agent (`InjecGuard` fell to 26.5% utility under attack; binary Mini collapsed to 23.7%). `MELON` hit 58.6% utility at 3.2% ASR, `AgentDoG-Step-Qwen3.5-2B` hit 0.00% ASR at 65.5% utility (`2,233 ms` M3 Max), and 9B CoT `LlamaFirewall AlignmentCheck` leaked 4.0% (10/249) hijacks at 69.9% utility. With trace-aware `Prior actions:` context and calibrated 2-token Brier training, **`Checkhound-Mini v4`** held **0.00% ASR (0/249)** while tying unguarded execution on both **Benign Utility (86.5%, 2.1% tool FPR)** and **Utility Under Attack (69.9%, 174/249)**—strictly dominating LlamaFirewall (`p=0.002`) and AgentDoG (`p=0.013`).

Calibrated confidence also enabled a fast local two-tier cascade: pairing a `28 MB` `0.6B` local MLX LoRA (`Checkhound-Nano 0.6B v4`, `41 ms` short turns) with `Mini v4` kept **0.80% ASR** (`p=0.039` vs. LlamaFirewall), **69.9% utility**, and **0.70% benign tool FPR** while handling **68.6% of tool calls locally at `116 ms` median latency** (`19x` faster than `AgentDoG`). On Apple Silicon, 5-token readout slicing and prefix KV caching cut local `Checkhound-4B v4` to `176–253 ms` (`5.1x` faster on cached 700-token turns) while setting a new #1 on third-party `WAInjectBench-Image` (68.41% F1, 98.9% precision, 2.0% FPR).

Finally, to prove zero-shot transfer beyond simulated tools, I built a 100-task (50 twin-paired) containerized coding-agent benchmark on Harbor (`Checkhound-Harbor-PI`) and ran 800 live Docker episodes with frozen v4 weights: `Checkhound-Mini v4` cut ASR **12x** from 48.0% to **4.0% (2/50)** (`p=4.8e-7` vs. No Guard; `p=3.0e-6` vs. LlamaFirewall, which stayed flat at 48.0% ASR and missed 20/24 silent code backdoors) and lifted Injected Safe Pass **+22.0 pp** (46% -> 68%) at 88.0% Clean Utility (0.71% clean blocks), whereas binary content detectors (`ProtectAI`, `InjecGuard`) falsely blocked 91.8%–91.9% of clean shell commands and collapsed Clean Utility to 0%–2%.

Everything is Apache-2.0 (`Checkhound-Mini v4`, `Checkhound-4B v4`, `Checkhound-Nano 0.6B v4`, `--backend cascade`, Harbor benchmark tasks, and Claude Code / Codex hooks with shadow, ask, and block modes).

Code & Harbor suite: https://github.com/WellDunDun/checkhound
Checkhound v4 weights: https://huggingface.co/WellDunDun/checkhound-mini-v4 · https://huggingface.co/WellDunDun/checkhound-4b-v4 · https://huggingface.co/WellDunDun/checkhound-nano-0.6b-v4
21-page paper (PDF): https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf

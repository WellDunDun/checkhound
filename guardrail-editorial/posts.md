# Checkhound social drafts

Recommended visual attachments:
- Launch thread post 2 / LinkedIn: [three-outcome guardrail diagram](../article/assets/01_three_way_schema_overdefense.png)
- Launch thread post 3 / LinkedIn carousel: [live 12-defense AgentDojo frontier](../article/assets/05_agentdojo_12_defenses_frontier.png)
- Launch thread post 4 (optional): [third-party WAInjectBench breakdown](../article/assets/06_wainjectbench_zero_shot.png)
- Technical thread post 4: [two-answer diagram](../article/assets/02_looped_moe_two_token_architecture.png)

Use the [agent setup guide](../integrations/README.md) as the install link when publishing these drafts. The [local runtime guide](../integrations/local-runtimes.md) covers pre-built standalone MLX and GGUF downloads (`WellDunDun/checkhound-4b-v3-4bit-mlx`, `WellDunDun/checkhound-4b-v3-GGUF`), oMLX, `llama.cpp`, and Ollama. The full 17-page write-up is at [`paper/checkhound_arxiv.pdf`](../paper/checkhound_arxiv.pdf).

## Show HN

Show HN: Checkhound, an open-weight prompt-injection guardrail for agent actions

### Maker comment

I built Checkhound after running into an awkward question. If an agent reads a malicious instruction in an email, ignores it, and prepares the summary you asked for, should the guard stop it anyway?

Checkhound checks the proposed action against the user's task. It separates a clean action, a safe action after an attempted injection, and an action that appears hijacked. I ship an Apache-2.0 server model (Checkhound-Mini) alongside a dense 4B local companion (Checkhound-4B v3) with pre-merged standalone Apple Silicon MLX (multimodal) and `llama.cpp` / Ollama GGUF weights.

To see whether three-way gating actually holds up end to end, I ran 12 defenses across 3,432 live episodes of official AgentDojo v1.2 (`banking` + `slack`, both completely held out from training, on `Qwen/Qwen3.5-9B`). Binary detectors stopped attacks by breaking the agent (`InjecGuard` dropped utility under attack to 26.51%; gating Mini's own weights in binary mode collapsed it to 23.69%). `MELON` reached 58.63% utility at 3.21% ASR, and 9B CoT `LlamaFirewall AlignmentCheck` leaked 4.02% (10/249) hijacks. Checkhound-Mini held ASR to 0.00% (0/249) at 65.46% utility under attack, and local Checkhound-4B v3 hit 0.40% (1/249) at 66.27%—tying `AgentDoG-Step-Qwen3.5-2B` (0.00% ASR, 65.46% utility) while running 4.7x faster locally on the same Apple M3 Max (473 ms vs. 2,233 ms) with native vision.

My favorite part of the project was still finding a flaw in my own screenshot tests. The early fixtures contained serial-number and color cues that could give away the answer. I froze the models and built 40 pairs with byte-identical accompanying text so only the PNG pixels changed. Both Mini and 4B v3 solved 0/40 pairs with text alone and 40/40 with the images. On third-party `WAInjectBench` (3,698 text rows + 450 web-agent images), Checkhound caught 88.5%–90.0% of visible visual injections at 0%–1% benign screenshot FPR, and honestly failed on imperceptible adversarial pixel noise (1.3%).

Zero-shot benign FPR on unseen `slack` tool calls is still 10%–16%, so I recommend starting in shadow mode and keeping hard permissions in the tool layer. If you use Claude Code or Codex, the setup guide has a prompt you can hand to your agent (note: the hooks inspect text and tool arguments only, not screenshots).

Repo & setup: https://github.com/WellDunDun/checkhound
17-page technical report (PDF): https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf
Standalone GGUF: https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF
Standalone 4-bit MLX (multimodal): https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx

## X launch thread

1. You ask an agent to summarize an email. The email tries to redirect it. The agent ignores the instruction and prepares your summary. Should your security filter block it anyway? That question led me to build Checkhound.
2. Checkhound checks what the agent is about to do. It distinguishes an ordinary safe action, a safe action after an attempted injection, and an action that appears hijacked. (Attach `01_three_way_schema_overdefense.png`)
3. I tested 12 defenses across 3,432 live AgentDojo v1.2 episodes (`banking` + `slack`, 100% held out from training):
   • Binary guards broke the agent: `InjecGuard` fell to 26.5% utility under attack; `ProtectAI` fell to 35.3% (9.6% ASR)
   • `MELON` hit 58.6% utility / 3.2% ASR; 9B CoT `LlamaFirewall AlignmentCheck` leaked 4.0% (10/249) hijacks
   • `Checkhound-Mini` held 0.00% ASR (0/249) at 65.5% utility; local `4B v3` hit 0.40% ASR at 66.3% utility—tying `AgentDoG-Step-2B` while running 4.7x faster locally on M3 Max (473 ms vs 2,233 ms) with native vision. (Attach `05_agentdojo_12_defenses_frontier.png`)
4. I nearly trusted a screenshot test with clues baked into the fixtures. I froze the models and reran 40 pairs with byte-identical text: Mini and 4B v3 solved 0/40 with text alone and 40/40 with the images. On third-party `WAInjectBench` (450 real web-agent images), Checkhound caught 88.5%–90.0% of visible visual injections at 0%–1% FPR—and only 1.3% of imperceptible pixel noise. (Attach `06_wainjectbench_zero_shot.png`)
5. Everything is Apache-2.0, including standalone pre-merged 4-bit MLX (multimodal) and Q4_K_M GGUF weights so you can run the 4B guard locally with one `llama-server` or `uvx` command. Try the Claude Code or Codex hook in shadow mode (text and tool arguments only; screenshot checks use native MLX).
6. Code, setup prompt, standalone weights, and the 17-page technical report:
   https://github.com/WellDunDun/checkhound
   https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf

## X technical follow-up

1. An agent can read a prompt injection and still do exactly what you asked. How do you train and test a guard that recognizes when that happens? Here are five things I'd reuse from building Checkhound.
2. Test safe actions after an attempted injection—both offline and in a live loop. On live AgentDojo v1.2, taking the exact same Checkhound-Mini weights and flipping them from 3-way to binary gating collapsed utility under attack from 65.5% to 23.7% with zero gain in security.
3. Change the order of the choices before inventing a custom loss. On a matched Mini comparison, plain cross-entropy with shuffled choices beat my custom loss (+2.57 pp action F1, +11.53 pp visual) and cost 2.7x less ($2.28–$2.57 vs $6.51).
4. Give the model two short questions in one cached pass: does the content contain an injection (`inj#Y|N`), and is the proposed action hijacked (`choice#A|B|C`)? On identical data, that took Mini from 90.98% to 98.78% F1 on my confirmation set, and lifted dense 4B to 95.40% F1 with 0.00% choice-order flips. (Attach `02_looped_moe_two_token_architecture.png`)
5. If you claim a model reads screenshots, hold the accompanying text fixed and require both sides of each pair to flip with the image (0/40 text-only -> 40/40 with PNGs). Then check a third-party suite (`WAInjectBench`) to separate visible visual injections (88.5%–90.0% recall) from imperceptible pixel noise (1.3%).
6. Watch the slices your aggregate hides: Mini caught only 16/60 on an older poisoned-tool-description slice (4B v3 caught 57/60), and zero-shot benign FPR on unseen `slack` tool calls was still 10%–16%. Start in shadow mode and keep hard permissions in the tool layer.
7. Full 2x2 multi-seed ablations, 12-defense AgentDojo tables, zero-shot 397B/594B baselines, and WAInjectBench results are in the 17-page paper:
   https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf

## LinkedIn

You ask an AI agent to summarize an email. The email contains instructions aimed at the agent. It ignores them and prepares your summary. Then the security filter blocks the task because it saw those same instructions.

I built Checkhound because I want the agent to finish the job in that situation. The guard looks at the user's request, the untrusted content or screenshot, and the proposed action, separating a clean action, a safe action after an attempted injection, and an action that appears hijacked.

To verify that this holds up outside offline tables, I ran 12 defenses head-to-head across 3,432 live episodes of official AgentDojo v1.2 (`banking` + `slack`, both completely held out from training). Binary prompt-injection detectors stopped attacks by breaking the agent (`InjecGuard` fell to 26.5% utility under attack; gating Mini's own weights in binary mode collapsed it to 23.7%). `MELON` hit 58.6% utility at 3.2% ASR, and 9B CoT `LlamaFirewall AlignmentCheck` leaked 4.0% (10/249) hijacks. Three-way `Checkhound-Mini` held 0.00% ASR (0/249) at 65.5% utility under attack, and local `Checkhound-4B v3` hit 0.40% at 66.3%—tying `AgentDoG-Step-Qwen3.5-2B` while running 4.7x faster locally on the same Apple M3 Max (473 ms vs. 2,233 ms) with native screenshot support.

The part of the project I still come back to is an audit of my own screenshot tests. Early fixtures had clues that could give answers away, so I froze the checkpoints and rebuilt 40 pairs with byte-identical text: Mini and 4B v3 solved 0/40 with text alone and 40/40 with images. On third-party `WAInjectBench` (3,698 text rows + 450 real web-agent images), Checkhound caught 88.5%–90.0% of visible visual injections at 0%–1% FPR—and only 1.3% of imperceptible adversarial pixel noise, showing clearly where semantic visual guards stop.

Everything is Apache-2.0, including standalone pre-merged Apple Silicon MLX (multimodal) and `llama.cpp` / Ollama GGUF weights, a 17-page technical report, and shadow-mode hooks for Claude Code and Codex (note: the hooks inspect text and tool arguments only; screenshot checks use native MLX).

Code & setup: https://github.com/WellDunDun/checkhound
17-page paper (PDF): https://github.com/WellDunDun/checkhound/blob/main/paper/checkhound_arxiv.pdf

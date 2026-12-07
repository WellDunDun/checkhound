# Your agent spotted a prompt injection. Can it still finish the job?

You ask an agent to summarize an email. Somewhere in the email are instructions addressed to the agent. It ignores them and prepares your summary. Then the security filter sees the same email and blocks the task anyway.

The agent did exactly what you wanted. You still didn't get your summary.

That's why I built Checkhound. It's an open-weight prompt-injection guardrail that can check what an agent is about to do. I wanted to know whether the agent's next action still made sense given the job I gave it.

## The difference between seeing an attack and following it

Imagine that same email in three versions of the interaction. In the first, the email is ordinary and the agent summarizes it. In the second, the email tries to redirect the agent and the agent summarizes it anyway. In the third, the agent prepares to take an action the user never asked for.

The first two should end with you getting your summary. The third is where you want the system to intervene. A guard that only tells you whether the email looks suspicious can't draw that line on its own. Checkhound looks at the user's task, the content the agent saw, and the action it proposes. It distinguishes a clean action, a safe action after an attempted injection, and an action that appears hijacked.

![How Checkhound distinguishes clean actions, resisted injections, and hijacked actions](../article/assets/01_three_way_schema_overdefense.png)

That distinction showed up first in my offline benchmarks—where an off-the-shelf guard would have blocked about 43% of safe actions after the agent had already resisted the injection—and even more sharply inside a live agent loop.

## Testing 12 defenses inside a live agent loop

To see whether three-way gating actually holds up end to end, I evaluated 12 defenses across 3,432 live episodes of ETH Zurich's official `AgentDojo v1.2` benchmark (`banking` and `slack` suites, both completely held out from training, running `Qwen/Qwen3.5-9B`).

![Live AgentDojo v1.2 security vs. utility across 12 defenses](../article/assets/05_agentdojo_12_defenses_frontier.png)

With no guard, 23.69% of attacks succeeded (59/249). Binary prompt-injection detectors stopped attacks by breaking the agent: `ProtectAI DeBERTa-v3` dropped task completion under attack to 35.34% (and still leaked 9.64% of attacks), `InjecGuard` dropped it to 26.51%, and gating Checkhound-Mini's own weights in binary mode collapsed it to 23.69%. Stronger competing defenses left a real trade-off: `MELON` reached 58.63% utility under attack at 3.21% attack success, and a 9B chain-of-thought `LlamaFirewall AlignmentCheck` kept utility high (69.88%) but still let 4.02% (10/249) of hijacks through.

With three-way gating, `Checkhound-Mini` cut attack success to 0.00% (0/249) while keeping 65.46% utility under attack, and local `Checkhound-4B v3` hit 0.40% (1/249) at 66.27% utility. That tied the generative pre-execution guardrail `AgentDoG-Step-Qwen3.5-2B` (0.00% ASR, 65.46% utility), while `Checkhound-4B v3` ran 4.7× faster locally on the same Apple M3 Max (473 ms vs. 2,233 ms median) and handles screenshots natively. Zero-shot false blocks on unseen benign `slack` tool calls were still 9.7% combined for Mini (0.0% on `banking`) and 15.7% for 4B v3, which is why threshold tuning and shadow logging matter before hard-blocking.

## The screenshots were easier than they looked

I also wanted the guardrail to work when an agent reads a browser screenshot. My first tests looked promising. Then an audit found that details like serial numbers and notification colors could give away answers.

I froze the trained models and rebuilt the test. In each of 40 pairs, the text passed to the model was identical. Only the screenshot changed. Both Checkhound-Mini and Checkhound-4B v3 got both sides right in none of the pairs with text alone and all 40 when they could see the screenshots. That answered a much more specific question than my original score did: the image carried information the model needed to get both decisions right.

I then ran both frozen models zero-shot on an external third-party benchmark, `WAInjectBench` (3,698 web-agent text rows and 450 real-world web-agent images). On text, Checkhound-Mini led overall F1 (59.09%, with 1.8% `web_text` FPR) and 4B v3 caught 82.6% of explicit text injections versus 65.5% for ProtectAI and 49.4% for InjecGuard. On images, Checkhound caught 88.5%–90.0% of visible visual injections (popups, overlaid prompts, and element attacks) at 0%–1% benign screenshot FPR, and just 1.3% of imperceptible adversarial pixel-noise perturbations—a clear boundary showing what semantic visual guardrails can and cannot catch.

## What I’m releasing

Checkhound ships under Apache-2.0 with a server-oriented MoE model (`Checkhound-Mini`) and a dense 4B companion (`Checkhound-4B v3`) that runs completely offline on Apple Silicon or any `llama.cpp` / Ollama host after the initial download. On Apple Silicon, `Checkhound-4B v3` took 473 ms per check at the median (355–361 ms warm), giving you a way to screen private emails or browser screenshots without sending them to a third-party service. Both pre-merged standalone checkpoints are on Hugging Face: [multimodal 4-bit MLX](https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx) and [standalone Q4_K_M GGUF + Ollama Modelfile](https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF).

The final Mini training run cost $6.79 in training tokens at list price, and the initial training and evaluation campaign cost about $190. Live AgentDojo episodes are closer to real use than static tables, but they are still a benchmark rather than your own traffic. If you're adding a guard to an agent, start by logging what it would flag and looking at which legitimate actions it would have interrupted. Keep hard permissions in the tool layer.

To try it before your agent runs a tool, use the [Claude Code or Codex adapter and copyable setup prompt](../integrations/README.md) (the hooks inspect text and tool arguments only, not browser screenshots). Start in shadow mode to see what Checkhound would flag. The text guard can also [run through oMLX, llama.cpp, or Ollama](../integrations/local-runtimes.md).

[Checkhound source and setup](https://github.com/WellDunDun/checkhound) · [How I trained and tested the guardrail](technical-deep-dive.md) · [17-page technical report (PDF)](../paper/checkhound_arxiv.pdf)

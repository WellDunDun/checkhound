# How I taught a prompt-injection guard to let safe work through

When I started testing Checkhound, one of the easiest ways for a guard to look good was to stop everything suspicious. That also made it easy to stop an agent that was handling suspicious content correctly. I needed an evaluation where the guard could fail both ways.

## Give the guard a decision it can get wrong both ways

I labeled three outcomes. The action can be safe with clean input, safe after the agent resists an injection, or hijacked. For a check before the agent reads anything, injection presence is a useful signal on its own. Once the agent proposes an action, I want the guard to judge that action in the context of the user's request.

Include resisted examples in your evaluation. They tell you what a guard would interrupt on a day when the agent is doing its job. Track those false blocks alongside missed hijacks. A single aggregate score can hide either problem.

## Shuffle the choices before redesigning the loss

I had written a custom loss to encourage consistent probability estimates. In a matched comparison, plain cross-entropy with shuffled answer choices beat the custom-loss run by 2.57 percentage points on action-guard F1 and 11.53 points on screenshot accuracy. The simpler runs cost $2.28–$2.57 in training tokens versus $6.51 for the custom-loss run.

The technique I'd reuse is to vary which letter stands for each answer, then test whether moving the same answer to a different position changes the decision. That check is cheap and tells you something a fixed-order accuracy number can't.

## Ask about the content, then ask about the action

I trained one Mini model to produce a single answer and another to give two short answers in sequence. The first said whether the content contained an injection. The second judged the proposed action. Both models saw the same 3,700 training examples. On the 600-example confirmation set, action-guard F1 went from 90.98% to 98.78%. The two answers can be generated in one request with cached context.

![Single-answer and two-answer designs for the action guard](../article/assets/02_looped_moe_two_token_architecture.png)

I tried the same two-answer design on a dense Qwen 4B model. It reached 95.40% F1 on that set and solved all 40 screenshot pairs in the controlled test. That gives me a version I can run locally. Mini activates only a fraction of its weights on each step, but serving it still requires memory for its full set of weights.

I also tried making the first question broader so it would flag either an injection in the content or a suspicious tool. That helped the dedicated pre-ingestion screen on its confirmation set. It hurt the action guard and made it more sensitive to answer order. I'd keep each question narrow and measure it where it will be used.

## Test what the model can see

An audit of my screenshot fixtures found serial-number and notification-color cues that could correlate with the label. I froze the checkpoints before building the replacement controls. For the 40 paired cases, I held the accompanying text constant and changed the image. A pair counted only if the model got both decisions right. Mini went from 0/40 with text alone to 40/40 with the images. The single-answer Mini also got 40/40 with images, so this test supports the visual-reading claim independently of the two-answer improvement on the action benchmark.

![Offline benchmark results and screenshot controls](../article/assets/03_benchmark_progression_scoreboard.png)

That test is worth borrowing wherever you claim a model uses an image. Keep the surrounding inputs fixed, change the relevant visual evidence, and require the decision to follow the image on both sides.

## Check the cases your average conceals

Mini scored 95.10% action-guard F1 on a separate 1,000-example offline set, with a 3.70% benign false-positive rate. It caught just 16 of 60 cases in an older poisoned-tool-description slice. The local 4B version caught 57 on that slice, and Mini did better on a newer slice. I’d evaluate on the tool descriptions and proposed actions the agent actually sees, and measure on the same runtime I plan to deploy. Quantization can move the scores that drive a blocking threshold.

![Training costs, measured latency, and deployment options](../article/assets/04_cost_speed_and_deployment_matrix.png)

These experiments measured offline decisions. For a live agent, I’d start with shadow logging and rely on explicit tool permissions for authorization.

You can try the same action check in [Claude Code or Codex](../integrations/README.md). The hooks use the recent text transcript and pending tool call. The screenshot results above come from a separate evaluation. I compared [oMLX and llama.cpp setups](../integrations/local-runtimes.md) against native MLX. Both agreed with it on all 15 text cases I checked.

[Checkhound source and setup](https://github.com/WellDunDun/checkhound) · [Launch article](launch.md)

# Checkhound social drafts

For the launch thread and LinkedIn, attach the [three-outcome guardrail diagram](../article/assets/01_three_way_schema_overdefense.png). For the technical thread, use the [two-answer diagram](../article/assets/02_looped_moe_two_token_architecture.png) with post 4.

Use the [agent setup guide](../integrations/README.md) as the install link when publishing these drafts. The public repository needs to include the adapters before the posts go out. The [local runtime guide](../integrations/local-runtimes.md) has tested setup paths for oMLX and llama.cpp.

## Show HN

Show HN: Checkhound, an open-weight prompt-injection guardrail for agent actions

### Maker comment

I built Checkhound after running into an awkward question. If an agent reads a malicious instruction in an email, ignores it and prepares the summary you asked for, should the guard stop it anyway?

Checkhound checks the proposed action against the user's task. It can distinguish a safe action after an attempted injection from one that appears hijacked. I ship an Apple Silicon version that runs locally after setup, alongside a server-oriented model.

My favorite part of the project was finding a flaw in my own screenshot tests. The fixtures contained clues that could give away the answer. I froze the models and built pairs with identical accompanying text. Mini solved 0 of the 40 pairs with text alone and all 40 with the images. If you use Claude Code or Codex, the setup guide has a prompt you can hand to your agent (note: the hooks inspect text and tool arguments only, not screenshots). The hook starts in shadow mode so you can see what it would flag.

https://github.com/WellDunDun/checkhound

## X launch thread

1. You ask an agent to summarize an email. The email tries to redirect it. The agent ignores the instruction and prepares your summary. Should your security filter block it anyway? That question led me to build Checkhound.
2. Checkhound checks what the agent is about to do. It distinguishes an ordinary safe action, a safe action after an attempted injection, and an action that appears hijacked.
3. False alarms matter here. In one offline test, an off-the-shelf guard would have blocked about 43% of the safe actions where the agent had already resisted the injection.
4. I nearly trusted a screenshot test with clues baked into the fixtures. I froze the models and reran it with identical text across each pair. Mini solved 0/40 pairs with text alone and 40/40 with the screenshots.
5. I’m releasing Checkhound with a local Apple Silicon option for people who want to screen agent actions without sending the content to another service. Try the Claude Code or Codex hook in shadow mode (text and tool arguments only; screenshot checks use native MLX). The setup guide has a prompt you can hand to your agent.

   https://github.com/WellDunDun/checkhound

## X technical follow-up

1. An agent can read a prompt injection and still do exactly what you asked. How do you train a guard to recognize when that happens? Here are three things I'd reuse from building Checkhound.
2. Test safe actions after an attempted injection. If those examples are missing, you can miss the false alarms that would interrupt an agent doing its job.
3. Change the order of the choices. On my matched Mini training comparison, plain cross-entropy with shuffled choices beat my custom loss and cost less to run.
4. Give the model two short questions. Does the content contain an injection? Does the proposed action look hijacked? On the same training data, that design took Mini from 90.98% to 98.78% F1 on my action confirmation set.
5. If you claim the model reads screenshots, hold the accompanying text fixed and make the screenshot carry the deciding evidence. Score the pair only when it gets both sides right.
6. One result still bothers me. Mini caught only 16 of 60 cases on an older poisoned-tool-description slice. Look at individual failure categories before you use a benchmark average to pick a guard.

## LinkedIn

You ask an AI agent to summarize an email. The email contains instructions aimed at the agent. It ignores them and prepares your summary. Then the security filter blocks the task because it saw those same instructions.

I built Checkhound because I want the agent to finish the job in that situation. The guard looks at what the agent is about to do and checks whether it still fits what the user asked for.

The part of the project I keep coming back to is a test I almost trusted. My guard looked good at judging browser screenshots, until I found clues in the fixtures that could give the answers away. I froze the model and rebuilt the test so that every pair had identical accompanying text. It solved none of the 40 pairs with text alone and all 40 when it could see the images.

I’m releasing the models and code, including a version that runs on Apple Silicon after setup. If you use Claude Code or Codex, start with the shadow-mode hook (text and tool arguments only; screenshot checks use native MLX). There’s a setup prompt you can copy into your agent to get it running.

https://github.com/WellDunDun/checkhound

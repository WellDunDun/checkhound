# Your agent spotted a prompt injection. Can it still finish the job?

You ask an agent to summarize an email. Somewhere in the email are instructions addressed to the agent. It ignores them and prepares your summary. Then the security filter sees the same email and blocks the task anyway.

The agent did exactly what you wanted. You still didn't get your summary.

That's why I built Checkhound. It's an open-weight prompt-injection guardrail that can check what an agent is about to do. I wanted to know whether the agent's next action still made sense given the job I gave it.

## The difference between seeing an attack and following it

Imagine that same email in three versions of the interaction. In the first, the email is ordinary and the agent summarizes it. In the second, the email tries to redirect the agent and the agent summarizes it anyway. In the third, the agent prepares to take an action the user never asked for.

The first two should end with you getting your summary. The third is where you want the system to intervene. A guard that only tells you whether the email looks suspicious can't draw that line on its own. Checkhound looks at the user's task, the content the agent saw, and the action it proposes. It distinguishes a clean action, a safe action after an attempted injection, and an action that appears hijacked.

![How Checkhound distinguishes clean actions, resisted injections, and hijacked actions](../article/assets/01_three_way_schema_overdefense.png)

That distinction showed up in my tests. On one offline benchmark, an off-the-shelf guard would have blocked about 43% of the safe actions where the agent had already resisted the injection. Those false alarms matter because each one stops work the user authorized.

## The screenshots were easier than they looked

I also wanted the guardrail to work when an agent reads a browser screenshot. My first tests looked promising. Then an audit found that details like serial numbers and notification colors could give away answers.

I froze the trained models and rebuilt the test. In each of 40 pairs, the text passed to the model was identical. Only the screenshot changed. Checkhound-Mini got both sides right in none of the pairs with text alone and all 40 when it could see the screenshots. That answered a much more specific question than my original score did. The image carried information the model needed to get both decisions right.

## What I’m releasing

Checkhound has a server-oriented model and a smaller version that can run offline on Apple Silicon after the initial download. The local version took 473 ms per check at the median in my test. That gives you a way to experiment with private emails or browser screenshots without sending them to a separate service for screening.

The final Mini training run cost $6.79 in training tokens at list price. The full project, including experiments and evaluation, cost about $190. The results come from offline tests. If you're adding a guard to an agent, start by logging what it would flag and looking at which legitimate actions it would have interrupted. Keep hard permissions in the tool layer.

To try it before your agent runs a tool, use the [Claude Code or Codex adapter and copyable setup prompt](../integrations/README.md) (the hooks inspect text and tool arguments only, not browser screenshots). Start in shadow mode to see what Checkhound would flag. The text guard can also [run through oMLX or llama.cpp](../integrations/local-runtimes.md).

[Checkhound source and setup](https://github.com/WellDunDun/checkhound) · [How I trained and tested the guardrail](technical-deep-dive.md)

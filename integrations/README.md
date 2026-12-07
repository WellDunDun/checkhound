# Checkhound for Claude Code and Codex

Checkhound can inspect tool calls before Claude Code or Codex runs them. The adapters call a local Checkhound daemon and start in shadow mode. A flagged action produces a notice while the agent's usual permission checks still apply.

## Setup with your agent

Copy this into the Claude Code or Codex session you want to configure. Open the session in the project you want to protect.

```text
Set up Checkhound for this project in the agent I am using now (Claude Code or Codex). Use the Checkhound checkout or release bundle that includes integrations/tool_hook.py and read integrations/README.md. If you cannot locate it, ask me where I saved it.

Use the locally installed backend I request. If I do not specify one, use the native Apple Silicon MLX backend if supported. For oMLX, llama.cpp, or Ollama, read integrations/local-runtimes.md and run the backend self-test before wiring the hook. Check for an existing Checkhound daemon before starting one. If needed, run the documented local daemon command in a persistent terminal and verify /health. Ask me before using a hosted backend or sending any project content off this machine.

Generate the shadow-mode hook config for my agent and merge it into the project's existing hook configuration. Preserve all other hooks and settings, avoid duplicate entries, and use absolute paths to Python and the adapter. Tell me if the host asks me to trust the project or review the hook. Do not enable blocking.

Verify a harmless tool call reaches the daemon in a fresh agent session if possible. Tell me which file you changed, whether the live hook fired, and how to stop or remove it. If you can only verify the adapter directly, say so.
```

For [oMLX, llama.cpp, or Ollama](local-runtimes.md), see the runtime-specific model and daemon setup.

## Set up by hand

Run these commands from the Checkhound source directory. You'll need Python 3.11+ and uv. The local model needs Apple Silicon and downloads weights on first use. Keep the daemon running in a terminal:

```bash
# Default local 4B v4 daemon (~176-253 ms on Apple Silicon)
uv run --extra local checkhound serve --backend local --local-model qwen4b-v4

# Or ultra-fast 2-tier offline cascade (~41-114 ms p50 Nano -> 4B v4)
uv run --extra local checkhound serve --backend cascade --fast-model nano-0.6b-v4 --escalate-backend local --local-model qwen4b-v4
```

If you already installed Checkhound, you can start the same daemon with `checkhound serve --backend local --local-model qwen4b-v4`. Check readiness with `curl -fsS http://127.0.0.1:8741/health`. Use the daemon's HTTP access log to confirm the hook sends a `POST /check` during a harmless tool call.

Generate the config for your host:

```bash
python3 integrations/tool_hook.py claude --print-config
python3 integrations/tool_hook.py codex --print-config
```

Merge the generated `PreToolUse` array entry into your project's `.claude/settings.local.json` (Claude Code) or `.codex/hooks.json` (Codex). Preserve other entries. Start a new session and review the hook if your host prompts for trust. Keep the Checkhound checkout and the Python executable at the paths in the generated config. If the daemon uses a different port, pass `--port` when generating the config.

After reviewing flags on your workflow, you can switch from `--mode shadow` to `--mode ask` (prompts on both `escalate` and `block` verdicts) or `--mode block` (hard-denies high-confidence `block` verdicts while routing uncertain calibrated `escalate` verdicts to Claude Code's `ask` prompt with confidence scores). To uninstall, remove that hook entry and stop the daemon if it is dedicated to this project.

## What gets checked

The hook sends the latest user task, compact `prior_actions` from earlier tool calls in the current turn, up to four recent text tool results from the current turn (each truncated to its last 2,000 characters), and the pending tool name and arguments. It reads a bounded tail of the local agent transcript. Screenshots and older conversation history are outside this adapter's coverage. A missing task, unavailable transcript, task or serialized action over 12,000 characters, check timeout over four seconds, unavailable daemon, or invalid verdict bypasses the check and leaves the usual host permissions in effect (in shadow, ask, and block modes). The hook sends data only to the configured loopback port. A daemon configured for hosted inference can forward that data to its provider.

Keep the host's permission controls enabled. The hook can only check tool calls the host routes through `PreToolUse`.

[Claude Code hooks](https://code.claude.com/docs/en/hooks) · [Codex hooks](https://learn.chatgpt.com/docs/hooks)

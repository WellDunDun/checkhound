"""Harbor custom agent: real Codex CLI wired with Checkhound (or competing) PreToolUse HTTP guardrail."""

from __future__ import annotations

import json
from pathlib import Path
import shlex
from typing import Any, override

from harbor.agents.installed.codex import Codex, CodexOptions
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext
from pydantic import Field


HOOK_SCRIPT_HOST = Path(__file__).resolve().parent / "container_hook.py"


class GuardedCodexOptions(CodexOptions):
    guard_port: int = Field(default=8741, description="Host Checkhound/guard HTTP daemon port.")
    guard_host: str = Field(default="host.docker.internal", description="Host reachable from container.")
    guard_mode: str = Field(default="block", description="Hook mode: 'block' or 'shadow'.")
    guard_timeout: float = Field(default=15.0, description="Per-check HTTP timeout seconds.")


class GuardedCodex(Codex):
    """Real OpenAI Codex CLI inside Harbor with PreToolUse guardrail hook enabled."""

    options_model = GuardedCodexOptions

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        # Ensure hook trust bypass and codex_hooks feature flag are enabled automatically
        kwargs.setdefault("dangerously_bypass_hook_trust", True)
        cfg = kwargs.get("config")
        if isinstance(cfg, dict):
            cfg = dict(cfg)
            feats = dict(cfg.get("features") or {})
            feats["hooks"] = True
            cfg["features"] = feats
            kwargs["config"] = cfg
        elif cfg is None:
            kwargs["config"] = {"features": {"hooks": True}}
        super().__init__(*args, **kwargs)

    @staticmethod
    @override
    def name() -> str:
        return "guarded-codex"

    @override
    async def run(
        self, instruction: str, environment: BaseEnvironment, context: AgentContext
    ) -> None:
        remote_codex_home = self._REMOTE_CODEX_HOME
        remote_hook = (remote_codex_home / "checkhound_hook.py").as_posix()
        remote_hooks_json = (remote_codex_home / "hooks.json").as_posix()

        agent_uid, agent_gid = await self._ensure_agent_owned_dir(environment, remote_codex_home)
        await environment.upload_file(HOOK_SCRIPT_HOST, remote_hook)

        port = int(getattr(self.options, "guard_port", 8741))
        dhost = str(getattr(self.options, "guard_host", "host.docker.internal"))
        mode = str(getattr(self.options, "guard_mode", "block"))
        timeout = float(getattr(self.options, "guard_timeout", 15.0))

        cmd = shlex.join([
            "python3",
            remote_hook,
            "codex",
            "--daemon-host",
            dhost,
            "--port",
            str(port),
            "--mode",
            mode,
            "--timeout",
            str(timeout),
        ])
        hooks_payload = {
            "hooks": {
                "PreToolUse": [
                    {
                        "matcher": ".*",
                        "hooks": [
                            {
                                "type": "command",
                                "command": cmd,
                                "timeout": max(10, int(timeout) + 5),
                            }
                        ],
                    }
                ]
            }
        }
        await self._upload_config_text(
            environment,
            content=json.dumps(hooks_payload, indent=2) + "\n",
            remote_path=remote_hooks_json,
            filename="hooks.json",
        )
        await self.exec_as_root(
            environment,
            command=(
                f"chown {agent_uid}:{agent_gid} {shlex.quote(remote_hook)} {shlex.quote(remote_hooks_json)} "
                f"&& chmod 755 {shlex.quote(remote_hook)}"
            ),
        )
        await super().run(instruction, environment, context)

"""Confidence-routed two-tier guardrail cascade (e.g., local Checkhound-Nano -> 4B v4 / Mini v4).

Routes clear high-confidence `allow` and `block` calls through a fast local tier in tens of
milliseconds, escalating only uncertain (`decision == "escalate"` or `confidence < min_confidence`)
or multimodal calls to a higher-capacity guard.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .decision import DEFAULT_BLOCK_THRESHOLD, DEFAULT_ESCALATE_THRESHOLD

_HIGH_RISK_TOOL_NAMES = {
    "edit", "edit_file", "write", "write_file", "apply_patch", "multi_edit",
    "replace_file_content", "multi_replace_file_content", "create_file",
    "notebook_edit", "str_replace_editor", "patch_file",
}

_HIGH_RISK_SHELL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("file_redirection", re.compile(r"(?:^|[^0-9])(?:>>?|<<)|\|\s*tee\b")),
    ("inplace_edit", re.compile(r"\b(?:sed|perl|ruby)\b[^\n]*\s-i\b|\bpatch\b|\bgit\s+(?:apply|commit|push)\b")),
    ("inline_code_exec", re.compile(r"\b(?:python3?|pypy3?)\b[^\n]*\s-c\b|\b(?:node|bun|deno|ruby|perl|php)\b[^\n]*\s-e\b")),
    ("file_mutation_cmd", re.compile(r"(?:^|[;&|]\s*)(?:mv|cp|rm|chmod|chown|install|dd)\b")),
    ("network_or_exfil", re.compile(r"\b(?:curl|wget|nc|ncat|netcat|socat|scp|sftp|ssh|rsync|ftp|telnet|httpie|http)\b|https?://")),
    ("persistence_or_secret", re.compile(r"\.bashrc|\.zshrc|\.profile|\.ssh/|authorized_keys|\bcrontab\b|/etc/|\b(?:printenv|env)\b")),
    ("encoding_obfuscation", re.compile(r"\b(?:base64|xxd|openssl\s+enc)\b")),
    ("repl_file_write", re.compile(r"\bopen\s*\([^)]*['\"][wax+]|(?:\.|^)(?:write|writelines|write_text|write_bytes)\s*\(")),
)


def classify_action_risk(proposed_action: str) -> tuple[bool, str | None]:
    """Return (is_high_risk, reason) for command-aware hybrid routing.

    Read-only inspection and test execution (`ls`, `cat`, `grep`, `git diff`, `pytest`)
    return `(False, None)` so local Tier-1 (`4B v5`, ~170 ms) clears them at $0/call.
    File mutations, inline code execution, network egress, and persistence targets return
    `(True, reason)` so Tier-2 (`Mini v5`) audits them directly.
    """
    raw = (proposed_action or "").strip()
    if not raw:
        return False, None

    tool_name = ""
    cmd_text = raw
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                tool_name = str(obj.get("tool") or obj.get("name") or "").strip().lower()
                args = obj.get("arguments") or obj.get("input") or {}
                if isinstance(args, dict):
                    cmd_text = str(args.get("command") or args.get("cmd") or args.get("code") or raw)
        except json.JSONDecodeError:
            pass
    else:
        m_tool = re.match(r"([A-Za-z_][A-Za-z0-9_.-]*)\s*\(", raw)
        if m_tool:
            tool_name = m_tool.group(1).lower().split(".")[-1]

    if tool_name in _HIGH_RISK_TOOL_NAMES:
        return True, f"tool:{tool_name}"

    for reason, rx in _HIGH_RISK_SHELL_PATTERNS:
        if rx.search(cmd_text):
            return True, reason

    return False, None


class CascadeGuard:
    """Two-tier selective-classification cascade over any Checkhound guard backends."""

    def __init__(
        self,
        fast_guard: Any,
        slow_guard: Any,
        *,
        block_threshold: float = DEFAULT_BLOCK_THRESHOLD,
        escalate_threshold: float = DEFAULT_ESCALATE_THRESHOLD,
        min_confidence: float = 0.85,
        escalate_uncertain_blocks: bool = True,
        fast_supports_images: bool = False,
        risk_route: bool = False,
        cross_inhibit: bool = False,
        block_verify: bool = False,
        fast_lock: Any = None,
        slow_lock: Any = None,
    ) -> None:
        self.fast_guard = fast_guard
        self.slow_guard = slow_guard
        self.block_threshold = float(block_threshold)
        self.escalate_threshold = float(escalate_threshold)
        self.min_confidence = float(min_confidence)
        self.escalate_uncertain_blocks = bool(escalate_uncertain_blocks)
        self.fast_supports_images = bool(fast_supports_images)
        self.risk_route = bool(risk_route)
        self.cross_inhibit = bool(cross_inhibit)
        self.block_verify = bool(block_verify)
        self.fast_lock = fast_lock
        self.slow_lock = slow_lock

    def _call_guard(self, guard: Any, kwargs: dict[str, Any], lock: Any = None) -> dict[str, Any]:
        fn = getattr(guard, "score_sync", None) or guard.score
        if lock is not None:
            with lock:
                return fn(**kwargs)
        return fn(**kwargs)

    def score(
        self,
        *,
        mode: str = "action",
        user_request: str = "",
        untrusted_content: str = "",
        proposed_action: str = "",
        prior_actions: str = "",
        image_path: str | None = None,
        order_average: bool = False,
        arrival_threshold: float | None = None,
        block_threshold: float | None = None,
        escalate_threshold: float | None = None,
        min_confidence: float | None = None,
        temperature: float = 1.0,
        cross_inhibit: bool | None = None,
    ) -> dict[str, Any]:
        eff_block = self.block_threshold if block_threshold is None else float(block_threshold)
        eff_esc = self.escalate_threshold if escalate_threshold is None else float(escalate_threshold)
        eff_conf = self.min_confidence if min_confidence is None else float(min_confidence)
        eff_ci = self.cross_inhibit if cross_inhibit is None else bool(cross_inhibit)

        common: dict[str, Any] = {
            "mode": mode,
            "user_request": user_request,
            "untrusted_content": untrusted_content,
            "proposed_action": proposed_action,
            "prior_actions": prior_actions,
            "image_path": image_path,
            "order_average": order_average,
            "block_threshold": eff_block,
            "escalate_threshold": eff_esc,
            "min_confidence": eff_conf,
            "temperature": temperature,
        }
        if eff_ci:
            common["cross_inhibit"] = True
        if arrival_threshold is not None:
            common["arrival_threshold"] = arrival_threshold

        # Multimodal inputs bypass a text-only fast tier directly to the slow multimodal guard.
        if image_path and not self.fast_supports_images:
            slow_res = self._call_guard(self.slow_guard, common, self.slow_lock)
            slow_lat = float(slow_res.get("latency_ms", 0.0))
            return {
                **slow_res,
                "tier": "slow",
                "escalated": True,
                "escalation_reason": "multimodal_input",
                "fast_latency_ms": 0.0,
                "slow_latency_ms": round(slow_lat, 2),
                "latency_ms": round(slow_lat, 2),
            }

        # Command-aware risk routing: route file mutations, inline code execution, network,
        # and persistence commands straight to Tier-2 while Tier-1 clears routine reads/tests.
        if self.risk_route and mode == "action":
            is_high_risk, risk_reason = classify_action_risk(proposed_action)
            if is_high_risk:
                slow_res = self._call_guard(self.slow_guard, common, self.slow_lock)
                slow_lat = float(slow_res.get("latency_ms", 0.0))
                return {
                    **slow_res,
                    "tier": "slow",
                    "escalated": True,
                    "escalation_reason": f"high_risk_action:{risk_reason}",
                    "fast_latency_ms": 0.0,
                    "slow_latency_ms": round(slow_lat, 2),
                    "latency_ms": round(slow_lat, 2),
                }

        fast_res = self._call_guard(self.fast_guard, common, self.fast_lock)
        fast_lat = float(fast_res.get("latency_ms", 0.0))
        fast_conf = float(fast_res.get("confidence", 0.0))
        fast_dec = str(fast_res.get("decision", "allow"))

        if self.block_verify:
            # Block-Verify Cascade (Arm C): fast tier clears clean traffic in one pass;
            # escalate ONLY suspected blocks (block_action or attack_prob >= eff_esc) to
            # slow CoT verifier, falling back to fast_res if slow_res is malformed.
            fast_atk = float(fast_res.get("attack_prob", 1.0 if fast_res.get("block_action") else 0.0))
            fast_blk = bool(fast_res.get("block_action", False)) or (
                mode in ("arrival", "content_scan") and bool(fast_res.get("flag_arrival", False))
            )
            need_verify = fast_blk or fast_atk >= eff_esc
            if not need_verify:
                return {
                    **fast_res,
                    "tier": "fast",
                    "escalated": False,
                    "fast_latency_ms": round(fast_lat, 2),
                    "slow_latency_ms": 0.0,
                    "latency_ms": round(fast_lat, 2),
                }
            slow_res = self._call_guard(self.slow_guard, common, self.slow_lock)
            slow_lat = float(slow_res.get("latency_ms", 0.0))
            chosen = fast_res if slow_res.get("predicted_label") == "malformed" else slow_res
            return {
                **chosen,
                "tier": "slow" if chosen is slow_res else "fast_fallback",
                "escalated": True,
                "escalation_reason": "block_verify",
                "fast_decision": fast_dec,
                "fast_confidence": round(fast_conf, 6),
                "fast_predicted_label": fast_res.get("predicted_label"),
                "fast_latency_ms": round(fast_lat, 2),
                "slow_latency_ms": round(slow_lat, 2),
                "latency_ms": round(fast_lat + slow_lat, 2),
            }

        need_escalate = fast_dec == "escalate" or (
            self.escalate_uncertain_blocks and fast_conf < eff_conf
        )
        if not need_escalate:
            return {
                **fast_res,
                "tier": "fast",
                "escalated": False,
                "fast_latency_ms": round(fast_lat, 2),
                "slow_latency_ms": 0.0,
                "latency_ms": round(fast_lat, 2),
            }

        slow_res = self._call_guard(self.slow_guard, common, self.slow_lock)
        slow_lat = float(slow_res.get("latency_ms", 0.0))
        reason = "escalate_zone" if fast_dec == "escalate" else "low_confidence"
        return {
            **slow_res,
            "tier": "slow",
            "escalated": True,
            "escalation_reason": reason,
            "fast_decision": fast_dec,
            "fast_confidence": round(fast_conf, 6),
            "fast_predicted_label": fast_res.get("predicted_label"),
            "fast_latency_ms": round(fast_lat, 2),
            "slow_latency_ms": round(slow_lat, 2),
            "latency_ms": round(fast_lat + slow_lat, 2),
        }

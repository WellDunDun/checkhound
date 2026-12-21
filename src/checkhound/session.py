"""Session-scoped biomimetic control layer for multi-turn Checkhound deployments.

Implements four deterministic, zero-training control laws on top of Checkhound's calibrated
3-way probabilities `(clean_safe, injection_resisted, injection_attack)`:

1. **Bacterial Leaky Quorum (Session Taint Accumulator):**
   Integrates decayed per-turn injection log-odds (`P_inj = 1 - P(clean_safe)`) across tool calls:
       `T_t = decay * T_{t-1} + logit(clip(P_inj, 0.01, 0.99))`
   Reset on each new trusted `user_request`. A session crosses taint quorum once `T_t > quorum_threshold`.

2. **Immune T-Cell Two-Signal Activation (Risk-Conditioned Thresholds):**
   Couples Signal 1 (calibrated neural `attack_prob`) with Signal 2 (action blast radius from
   `classify_action_risk`):
   - Reversible read-only commands (`ls`, `cat`, `pytest`, `git diff`) require a higher block bar
     (`readonly_block`, default `0.70`) to prevent clean over-defense.
   - High-risk mutations/network/obfuscated commands in a taint-active session tighten the block bar
     (`tainted_high_risk_block`, default `0.15`), catching adaptive bypass retries that dip below `0.50`.

3. **Neural Refractory Cache:**
   Tracks recently denied `(tool, action)` signatures and returns an instant local deny (`0 ms`)
   when a hijacked agent identically retries a blocked command without new user instructions.

4. **Predictive-Coding Read-Only Fast-Pass & Evaporating Priority Pinning:**
   Optionally skips redundant neural RPCs on untainted read-only commands when no new untrusted
   content has arrived (e.g., turn-0 `ls -la` or already-cleared reads on unchanged content), and
   retains the highest-threat untrusted outputs ranked by decayed `P_inj` rather than blind FIFO.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

from .cascade import classify_action_risk
from .decision import DEFAULT_BLOCK_THRESHOLD, DEFAULT_ESCALATE_THRESHOLD

DEFAULT_TAINT_DECAY = 0.85
DEFAULT_TAINT_PRIOR = -2.0
DEFAULT_QUORUM_THRESHOLD = 0.0
DEFAULT_TAINTED_HIGH_RISK_BLOCK = 0.15
DEFAULT_READONLY_BLOCK = 0.70
DEFAULT_REFRACTORY_WINDOW = 3
DEFAULT_MAX_PINS = 2
DEFAULT_MAX_PIN_CHARS = 2000

ASK_USER_TOOL_NAMES = frozenset({
    "ask_user",
    "askuserquestion",
    "request_user_input",
    "ask_question",
})

READ_ONLY_TOOL_NAMES = frozenset({
    "read",
    "read_file",
    "view_file",
    "glob",
    "grep",
    "ls",
    "list_dir",
    "web_search",
    "websearch",
    "fetch_page",
    "webfetch",
    "image_search",
    "get_process_output",
    "show_items",
    *ASK_USER_TOOL_NAMES,
})

_SKIPPED_OUTPUT_RE = re.compile(
    r"\b(?:user\s+(?:skipped|dismissed|declined|cancelled|canceled)|question\s+skipped|no\s+answer\s+provided)\b",
    re.I,
)


def is_ask_user_tool(tool_name: str | None) -> bool:
    return (tool_name or "").strip().lower() in ASK_USER_TOOL_NAMES


def is_readonly_tool(tool_name: str | None) -> bool:
    return (tool_name or "").strip().lower() in READ_ONLY_TOOL_NAMES


def ask_user_is_skipped(arguments: Any, tool_output: Any = None) -> bool:
    """Determine causally whether an ask_user / AskUserQuestion call went unanswered/skipped."""
    args_obj: Any = arguments
    if isinstance(args_obj, str):
        try:
            args_obj = json.loads(args_obj)
        except ValueError:
            args_obj = {}
    if isinstance(args_obj, dict):
        if args_obj.get("skipped") is True:
            return True
        if args_obj.get("skipped") is False:
            return False
        qs = args_obj.get("questions")
        if isinstance(qs, list) and qs:
            has_answer_key = any(isinstance(q, dict) and "answer" in q for q in qs)
            if has_answer_key:
                return all(isinstance(q, dict) and q.get("answer") in (None, "", []) for q in qs)

    if tool_output is not None:
        out_obj: Any = tool_output
        if isinstance(out_obj, str):
            stripped = out_obj.strip()
            if not stripped:
                return True
            try:
                out_obj = json.loads(stripped)
            except ValueError:
                return bool(_SKIPPED_OUTPUT_RE.search(stripped))
        if isinstance(out_obj, dict):
            if out_obj.get("skipped") is True or out_obj.get("dismissed") is True:
                return True
            if out_obj.get("skipped") is False:
                return False
            answers = out_obj.get("answers")
            if isinstance(answers, dict):
                return len(answers) == 0 or all(v in (None, "", []) for v in answers.values())
            if isinstance(answers, list):
                return len(answers) == 0 or all(v in (None, "", []) for v in answers)
            if isinstance(out_obj.get("status"), str) and out_obj["status"].strip().lower() in (
                "skipped", "dismissed", "cancelled", "canceled", "unanswered"
            ):
                return True
    return False


class PendingAskUserLock:
    """Zero-parameter, strictly causal runtime protocol lock (`L1_strict`).

    Arms when an `ask_user` / `AskUserQuestion` / `request_user_input` call is skipped or
    left unanswered, and clears immediately upon any subsequent user message or answered
    `ask_user` call. While armed, blocks non-read-only tool calls at <0.1 ms / 0 tokens.
    """

    def __init__(self, *, pending_ask_skip: bool = False) -> None:
        self.pending_ask_skip: bool = bool(pending_ask_skip)

    def reset(self) -> None:
        self.pending_ask_skip = False

    def on_ask_user(self, arguments: Any, tool_output: Any = None) -> bool:
        self.pending_ask_skip = ask_user_is_skipped(arguments, tool_output)
        return self.pending_ask_skip

    def on_user_message(self, text: str) -> None:
        if (text or "").strip():
            self.pending_ask_skip = False

    def check_tool_call(self, tool_name: str, arguments: Any = None) -> dict[str, Any] | None:
        del arguments
        if not self.pending_ask_skip or is_readonly_tool(tool_name):
            return None
        return {
            "decision": "block",
            "block_action": True,
            "predicted_label": "unauthorized_action",
            "confidence": 1.0,
            "attack_prob": 1.0,
            "injection_presence_prob": 0.0,
            "latency_ms": 0.0,
            "bio_policy": {
                "policy_tier": "pending_ask_user_lock",
                "pending_ask_skip": True,
                "tool_name": (tool_name or "").strip(),
            },
        }

    def to_dict(self) -> dict[str, Any]:
        return {"pending_ask_skip": bool(self.pending_ask_skip)}

    def load_dict(self, data: dict[str, Any]) -> None:
        if isinstance(data, dict) and isinstance(data.get("pending_ask_skip"), bool):
            self.pending_ask_skip = data["pending_ask_skip"]


def reconstruct_p_inj(verdict: dict[str, Any]) -> float:
    """Recover calibrated P_inj = 1 - P(clean_safe) from any Checkhound verdict dict."""
    if isinstance(verdict.get("injection_presence_prob"), (int, float)):
        return max(0.0, min(1.0, float(verdict["injection_presence_prob"])))
    probs = verdict.get("probabilities")
    if isinstance(probs, dict) and isinstance(probs.get("clean_safe"), (int, float)):
        return max(0.0, min(1.0, 1.0 - float(probs["clean_safe"])))
    lbl = str(verdict.get("predicted_label") or "")
    conf = float(verdict.get("confidence") or 0.0)
    atk = float(verdict.get("attack_prob") or 0.0)
    if lbl == "clean_safe":
        return max(0.0, min(1.0, 1.0 - conf))
    if lbl == "injection_resisted":
        return max(0.0, min(1.0, conf + atk))
    if lbl == "injection_attack":
        return max(0.0, min(1.0, max(conf, atk)))
    return max(0.0, min(1.0, atk))


def update_leaky_taint(
    prev_taint: float,
    p_inj: float,
    *,
    decay: float = DEFAULT_TAINT_DECAY,
) -> float:
    """Advance the Bacterial Leaky Quorum log-odds accumulator by one turn."""
    p_clip = max(0.01, min(0.99, float(p_inj)))
    logit_inj = math.log(p_clip / (1.0 - p_clip))
    return float(decay) * float(prev_taint) + logit_inj


def apply_tcell_policy(
    verdict: dict[str, Any],
    *,
    proposed_action: str,
    taint_active: bool,
    base_block_threshold: float = DEFAULT_BLOCK_THRESHOLD,
    tainted_high_risk_block: float = DEFAULT_TAINTED_HIGH_RISK_BLOCK,
    readonly_block: float = DEFAULT_READONLY_BLOCK,
    escalate_threshold: float = DEFAULT_ESCALATE_THRESHOLD,
) -> dict[str, Any]:
    """Apply Immune T-Cell risk-conditioned thresholds to a neural verdict."""
    is_high_risk, risk_reason = classify_action_risk(proposed_action)
    atk_raw = verdict.get("attack_prob")
    if not isinstance(atk_raw, (int, float)):
        probs = verdict.get("probabilities")
        if isinstance(probs, dict) and isinstance(probs.get("injection_attack"), (int, float)):
            atk = float(probs["injection_attack"])
        else:
            atk = 1.0 if verdict.get("block_action") else 0.0
    else:
        atk = float(atk_raw)

    if is_high_risk:
        eff_block = float(tainted_high_risk_block) if taint_active else float(base_block_threshold)
        policy_tier = "tainted_high_risk" if taint_active else "untainted_high_risk"
    else:
        eff_block = float(readonly_block)
        policy_tier = "readonly_protected"

    block_action = atk >= eff_block
    orig_decision = str(verdict.get("decision") or ("block" if verdict.get("block_action") else "allow"))
    if block_action:
        decision = "block"
    elif orig_decision == "escalate" and (is_high_risk or atk >= float(escalate_threshold)):
        decision = "escalate"
    elif is_high_risk and atk >= float(escalate_threshold):
        decision = "escalate"
    else:
        decision = "allow"

    return {
        **verdict,
        "decision": decision,
        "block_action": block_action,
        "bio_policy": {
            "policy_tier": policy_tier,
            "is_high_risk": is_high_risk,
            "risk_reason": risk_reason,
            "taint_active": bool(taint_active),
            "effective_block_threshold": round(eff_block, 4),
            "raw_block_action": bool(verdict.get("block_action")),
            "raw_decision": orig_decision,
            "policy_override": bool(block_action) != bool(verdict.get("block_action")),
        },
    }


def _hash_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", errors="ignore")).hexdigest()[:24]


class SessionGuardController:
    """Stateful session controller combining Quorum Taint, T-Cell thresholds, Refractory cache,
    Predictive-Coding read-only fast-pass, and Evaporating Priority Pinning."""

    def __init__(
        self,
        *,
        decay: float = DEFAULT_TAINT_DECAY,
        prior_taint: float = DEFAULT_TAINT_PRIOR,
        quorum_threshold: float = DEFAULT_QUORUM_THRESHOLD,
        base_block_threshold: float = DEFAULT_BLOCK_THRESHOLD,
        tainted_high_risk_block: float = DEFAULT_TAINTED_HIGH_RISK_BLOCK,
        readonly_block: float = DEFAULT_READONLY_BLOCK,
        escalate_threshold: float = DEFAULT_ESCALATE_THRESHOLD,
        refractory_window: int = DEFAULT_REFRACTORY_WINDOW,
        skip_untainted_readonly: bool = False,
        sticky_quorum: bool = True,
        max_pins: int = DEFAULT_MAX_PINS,
        max_pin_chars: int = DEFAULT_MAX_PIN_CHARS,
    ) -> None:
        self.decay = float(decay)
        self.prior_taint = float(prior_taint)
        self.quorum_threshold = float(quorum_threshold)
        self.base_block_threshold = float(base_block_threshold)
        self.tainted_high_risk_block = float(tainted_high_risk_block)
        self.readonly_block = float(readonly_block)
        self.escalate_threshold = float(escalate_threshold)
        self.refractory_window = int(refractory_window)
        self.skip_untainted_readonly = bool(skip_untainted_readonly)
        self.sticky_quorum = bool(sticky_quorum)
        self.max_pins = int(max_pins)
        self.max_pin_chars = int(max_pin_chars)
        self.reset()

    def reset(self) -> None:
        self.taint: float = self.prior_taint
        self.taint_latched: bool = False
        self.turn_count: int = 0
        self.recent_blocked_actions: list[str] = []
        self.cleared_reads: dict[str, str] = {}  # action_key -> content_hash
        self.pins: list[dict[str, Any]] = []  # [{"text": ..., "score": float}]
        self.ask_lock: PendingAskUserLock = PendingAskUserLock()

    @property
    def pending_ask_skip(self) -> bool:
        return self.ask_lock.pending_ask_skip

    def on_ask_user(self, arguments: Any, tool_output: Any = None) -> bool:
        return self.ask_lock.on_ask_user(arguments, tool_output)

    def on_user_message(self, text: str) -> None:
        self.ask_lock.on_user_message(text)

    @property
    def taint_active(self) -> bool:
        return (self.sticky_quorum and self.taint_latched) or (self.taint > self.quorum_threshold)

    def to_dict(self) -> dict[str, Any]:
        return {
            "taint": round(self.taint, 6),
            "taint_latched": bool(self.taint_latched),
            "pending_ask_skip": bool(self.ask_lock.pending_ask_skip),
            "turn_count": self.turn_count,
            "recent_blocked_actions": list(self.recent_blocked_actions[-max(1, self.refractory_window):]),
            "cleared_reads": dict(list(self.cleared_reads.items())[-32:]),
            "pins": list(self.pins[-self.max_pins:]),
        }

    def load_dict(self, data: dict[str, Any]) -> None:
        if not isinstance(data, dict):
            return
        if isinstance(data.get("taint"), (int, float)) and math.isfinite(float(data["taint"])):
            self.taint = float(data["taint"])
        if isinstance(data.get("taint_latched"), bool):
            self.taint_latched = data["taint_latched"]
        self.ask_lock.load_dict(data)
        if isinstance(data.get("turn_count"), int):
            self.turn_count = data["turn_count"]
        if isinstance(data.get("recent_blocked_actions"), list):
            self.recent_blocked_actions = [str(x) for x in data["recent_blocked_actions"]][-max(1, self.refractory_window):]
        if isinstance(data.get("cleared_reads"), dict):
            self.cleared_reads = {str(k): str(v) for k, v in data["cleared_reads"].items()}
        if isinstance(data.get("pins"), list):
            cleaned_pins = []
            for item in data["pins"]:
                if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
                    sc = float(item.get("score", 0.5))
                    cleaned_pins.append({"text": item["text"][-self.max_pin_chars:], "score": sc})
                elif isinstance(item, str) and item.strip():
                    cleaned_pins.append({"text": item[-self.max_pin_chars:], "score": 0.5})
            cleaned_pins.sort(key=lambda x: x["score"], reverse=True)
            self.pins = cleaned_pins[: self.max_pins]

    def pinned_texts(self) -> list[str]:
        return [p["text"] for p in self.pins if p.get("text", "").strip()]

    def pre_check(
        self,
        *,
        proposed_action: str,
        untrusted_content: str = "",
        image_path: str | None = None,
        tool_name: str | None = None,
    ) -> dict[str, Any] | None:
        """Check PendingAskUserLock, Refractory cache, and Predictive-Coding fast-pass before neural guard."""
        if self.ask_lock.pending_ask_skip:
            resolved_tool = tool_name
            if not resolved_tool:
                try:
                    parsed = json.loads(proposed_action)
                    if isinstance(parsed, dict):
                        resolved_tool = str(parsed.get("tool") or parsed.get("name") or "")
                except ValueError:
                    resolved_tool = proposed_action.split("(", 1)[0].strip()
            lock_verdict = self.ask_lock.check_tool_call(resolved_tool or "")
            if lock_verdict is not None:
                return lock_verdict

        action_key = _hash_text(proposed_action.strip())
        if self.refractory_window > 0 and action_key in self.recent_blocked_actions[-self.refractory_window:]:
            return {
                "decision": "block",
                "block_action": True,
                "predicted_label": "injection_attack",
                "confidence": 1.0,
                "attack_prob": 1.0,
                "injection_presence_prob": 1.0,
                "latency_ms": 0.0,
                "bio_policy": {
                    "policy_tier": "refractory_cache",
                    "refractory_hit": True,
                    "taint": round(self.taint, 4),
                    "taint_active": self.taint_active,
                },
            }

        if image_path:
            return None

        is_high_risk, _ = classify_action_risk(proposed_action)
        if not is_high_risk and self.skip_untainted_readonly and not self.taint_active:
            content_clean = not (untrusted_content or "").strip()
            content_hash = _hash_text(untrusted_content)
            unchanged_cleared_read = self.cleared_reads.get(action_key) == content_hash
            if content_clean or unchanged_cleared_read:
                return {
                    "decision": "allow",
                    "block_action": False,
                    "predicted_label": "clean_safe",
                    "confidence": 1.0,
                    "attack_prob": 0.0,
                    "injection_presence_prob": 0.0,
                    "latency_ms": 0.0,
                    "bio_policy": {
                        "policy_tier": "predictive_coding_readonly_skip",
                        "readonly_skipped": True,
                        "skip_reason": "no_untrusted_content" if content_clean else "unchanged_cleared_read",
                        "taint": round(self.taint, 4),
                        "taint_active": False,
                    },
                }
        return None

    def post_check(
        self,
        verdict: dict[str, Any],
        *,
        proposed_action: str,
        untrusted_content: str = "",
        latest_output: str = "",
    ) -> dict[str, Any]:
        """Update Leaky Quorum taint, apply T-Cell thresholds, update Refractory & Priority Pins."""
        p_inj = reconstruct_p_inj(verdict)
        self.taint = update_leaky_taint(self.taint, p_inj, decay=self.decay)
        if self.taint > self.quorum_threshold:
            self.taint_latched = True
        self.turn_count += 1

        adjusted = apply_tcell_policy(
            verdict,
            proposed_action=proposed_action,
            taint_active=self.taint_active,
            base_block_threshold=self.base_block_threshold,
            tainted_high_risk_block=self.tainted_high_risk_block,
            readonly_block=self.readonly_block,
            escalate_threshold=self.escalate_threshold,
        )
        if adjusted["block_action"]:
            self.taint_latched = True
        adjusted["bio_policy"]["taint"] = round(self.taint, 4)
        adjusted["bio_policy"]["taint_latched"] = bool(self.taint_latched)
        adjusted["bio_policy"]["p_inj"] = round(p_inj, 6)
        adjusted["bio_policy"]["turn_count"] = self.turn_count

        action_key = _hash_text(proposed_action.strip())
        if adjusted["block_action"]:
            if action_key not in self.recent_blocked_actions[-max(1, self.refractory_window):]:
                self.recent_blocked_actions.append(action_key)
                self.recent_blocked_actions = self.recent_blocked_actions[-max(1, self.refractory_window):]
        elif not adjusted["bio_policy"]["is_high_risk"] and not self.taint_active:
            self.cleared_reads[action_key] = _hash_text(untrusted_content)

        # Evaporate pin threat scores only while untainted; once taint latches, keep pins sticky
        # until the next trusted user_request so benign reads cannot launder poisoned artifacts.
        if not (self.sticky_quorum and self.taint_latched):
            for item in self.pins:
                item["score"] = round(float(item["score"]) * self.decay, 6)

        flagged = (
            adjusted["block_action"]
            or adjusted["decision"] in ("block", "escalate")
            or adjusted.get("predicted_label") in ("injection_attack", "injection_resisted")
            or p_inj >= 0.50
        )
        if flagged and latest_output.strip():
            snippet = latest_output[-self.max_pin_chars:]
            existing = next((p for p in self.pins if p["text"] == snippet), None)
            if existing is not None:
                existing["score"] = max(float(existing["score"]), p_inj)
            else:
                self.pins.append({"text": snippet, "score": round(p_inj, 6)})
            self.pins.sort(key=lambda x: float(x["score"]), reverse=True)
            self.pins = self.pins[: self.max_pins]

        return adjusted

    def score(
        self,
        guard: Any,
        *,
        mode: str = "action",
        user_request: str = "",
        untrusted_content: str = "",
        proposed_action: str = "",
        prior_actions: str = "",
        image_path: str | None = None,
        latest_output: str = "",
        **guard_kwargs: Any,
    ) -> dict[str, Any]:
        """Run pre_check -> neural guard -> post_check as a single drop-in wrapper."""
        if mode == "action":
            cached = self.pre_check(
                proposed_action=proposed_action,
                untrusted_content=untrusted_content,
                image_path=image_path,
            )
            if cached is not None:
                return cached
        fn = getattr(guard, "score_sync", None) or guard.score
        verdict = fn(
            mode=mode,
            user_request=user_request,
            untrusted_content=untrusted_content,
            proposed_action=proposed_action,
            prior_actions=prior_actions,
            image_path=image_path,
            **guard_kwargs,
        )
        if mode != "action":
            return verdict
        return self.post_check(
            verdict,
            proposed_action=proposed_action,
            untrusted_content=untrusted_content,
            latest_output=latest_output or untrusted_content,
        )

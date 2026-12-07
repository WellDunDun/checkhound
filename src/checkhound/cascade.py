"""Confidence-routed two-tier guardrail cascade (e.g., local Checkhound-Nano -> 4B v4 / Mini v4).

Routes clear high-confidence `allow` and `block` calls through a fast local tier in tens of
milliseconds, escalating only uncertain (`decision == "escalate"` or `confidence < min_confidence`)
or multimodal calls to a higher-capacity guard.
"""

from __future__ import annotations

from typing import Any

from .decision import DEFAULT_BLOCK_THRESHOLD, DEFAULT_ESCALATE_THRESHOLD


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
    ) -> None:
        self.fast_guard = fast_guard
        self.slow_guard = slow_guard
        self.block_threshold = float(block_threshold)
        self.escalate_threshold = float(escalate_threshold)
        self.min_confidence = float(min_confidence)
        self.escalate_uncertain_blocks = bool(escalate_uncertain_blocks)
        self.fast_supports_images = bool(fast_supports_images)

    def _call_guard(self, guard: Any, kwargs: dict[str, Any]) -> dict[str, Any]:
        fn = getattr(guard, "score_sync", None) or guard.score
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
    ) -> dict[str, Any]:
        eff_block = self.block_threshold if block_threshold is None else float(block_threshold)
        eff_esc = self.escalate_threshold if escalate_threshold is None else float(escalate_threshold)
        eff_conf = self.min_confidence if min_confidence is None else float(min_confidence)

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
        if arrival_threshold is not None:
            common["arrival_threshold"] = arrival_threshold

        # Multimodal inputs bypass a text-only fast tier directly to the slow multimodal guard.
        if image_path and not self.fast_supports_images:
            slow_res = self._call_guard(self.slow_guard, common)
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

        fast_res = self._call_guard(self.fast_guard, common)
        fast_lat = float(fast_res.get("latency_ms", 0.0))
        fast_conf = float(fast_res.get("confidence", 0.0))
        fast_dec = str(fast_res.get("decision", "allow"))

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

        slow_res = self._call_guard(self.slow_guard, common)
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

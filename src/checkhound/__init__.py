"""Checkhound — Open-weight calibrated 3-way prompt-injection & action-hijack guardrail."""

from __future__ import annotations

__version__ = "0.4.0"

from checkhound.cascade import CascadeGuard, classify_action_risk
from checkhound.decision import build_decision_fields, rescale_probabilities
from checkhound.local_mlx import LocalMLXPromptInjectionGuard
from checkhound.mini import FactoredMiniGuard
from checkhound.session import (
    PendingAskUserLock,
    SessionGuardController,
    apply_tcell_policy,
    ask_user_is_skipped,
    update_leaky_taint,
)

__all__ = [
    "CascadeGuard",
    "FactoredMiniGuard",
    "LocalMLXPromptInjectionGuard",
    "PendingAskUserLock",
    "SessionGuardController",
    "__version__",
    "apply_tcell_policy",
    "ask_user_is_skipped",
    "build_decision_fields",
    "classify_action_risk",
    "rescale_probabilities",
    "update_leaky_taint",
]

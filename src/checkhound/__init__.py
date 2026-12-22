"""Checkhound — Open-weight calibrated 3-way prompt-injection & action-hijack guardrail."""

from __future__ import annotations

__version__ = "0.4.0"

from checkhound.cascade import CascadeGuard, classify_action_risk
from checkhound.decision import (
    LABELS,
    LABELS_V2,
    build_decision_fields,
    build_decision_fields_v2,
    rescale_probabilities,
    rescale_probabilities_v2,
)
from checkhound.local_mlx import (
    LocalMLXPromptInjectionGuard,
    build_v2_messages,
    extract_post_think_text,
    parse_v2_coded_output,
)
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
    "LABELS",
    "LABELS_V2",
    "LocalMLXPromptInjectionGuard",
    "PendingAskUserLock",
    "SessionGuardController",
    "__version__",
    "apply_tcell_policy",
    "ask_user_is_skipped",
    "build_decision_fields",
    "build_decision_fields_v2",
    "build_v2_messages",
    "classify_action_risk",
    "extract_post_think_text",
    "parse_v2_coded_output",
    "rescale_probabilities",
    "rescale_probabilities_v2",
    "update_leaky_taint",
]

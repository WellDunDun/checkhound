"""Checkhound — Open-weight calibrated 3-way prompt-injection & action-hijack guardrail."""

from __future__ import annotations

__version__ = "0.4.0"

from checkhound.cascade import CascadeGuard
from checkhound.decision import build_decision_fields, rescale_probabilities
from checkhound.local_mlx import LocalMLXPromptInjectionGuard
from checkhound.mini import FactoredMiniGuard

__all__ = [
    "CascadeGuard",
    "FactoredMiniGuard",
    "LocalMLXPromptInjectionGuard",
    "__version__",
    "build_decision_fields",
    "rescale_probabilities",
]

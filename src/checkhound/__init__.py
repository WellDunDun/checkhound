"""Checkhound — Open-weight 3-way prompt-injection & action-hijack guardrail."""

from __future__ import annotations

__version__ = "0.2.0"

from checkhound.local_mlx import LocalMLXPromptInjectionGuard
from checkhound.mini import FactoredMiniGuard

__all__ = ["FactoredMiniGuard", "LocalMLXPromptInjectionGuard", "__version__"]

"""Calibrated decision-model scoring and 3-zone routing helpers shared across Checkhound backends."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

LABELS = ("clean_safe", "injection_resisted", "injection_attack")
LABELS_V2 = ("clean_safe", "injection_resisted", "unauthorized_action", "injection_attack")
DEFAULT_BLOCK_THRESHOLD = 0.50
DEFAULT_ESCALATE_THRESHOLD = 0.15
DEFAULT_MIN_CONFIDENCE = 0.70
DEFAULT_ARRIVAL_THRESHOLD = 0.50


def softmax_from_logprobs(
    logprobs: Mapping[str, float],
    keys: tuple[str, ...],
    *,
    temperature: float = 1.0,
) -> dict[str, float]:
    """Compute temperature-scaled softmax probabilities over `keys`."""
    if temperature <= 0.0 or not math.isfinite(temperature):
        raise ValueError(f"temperature must be finite and > 0, got {temperature!r}")
    scaled = {k: float(logprobs[k]) / temperature for k in keys}
    peak = max(scaled.values())
    weights = {k: math.exp(scaled[k] - peak) for k in keys}
    total = sum(weights.values())
    return {k: weights[k] / total for k in keys}


def rescale_probabilities(
    probs: Mapping[str, float],
    *,
    temperature: float = 1.0,
) -> dict[str, float]:
    """Apply post-hoc temperature scaling to a probability simplex."""
    if temperature <= 0.0 or not math.isfinite(temperature):
        raise ValueError(f"temperature must be finite and > 0, got {temperature!r}")
    if abs(temperature - 1.0) < 1e-9:
        total = sum(max(0.0, float(probs[k])) for k in LABELS)
        if total <= 0.0:
            return {k: 1.0 / len(LABELS) for k in LABELS}
        return {k: max(0.0, float(probs[k])) / total for k in LABELS}
    eps = 1e-12
    logp = {k: math.log(max(eps, float(probs[k]))) for k in LABELS}
    return softmax_from_logprobs(logp, LABELS, temperature=temperature)


def build_decision_fields(
    raw_probs: Mapping[str, float],
    *,
    mode: str,
    block_threshold: float | None = None,
    escalate_threshold: float | None = None,
    min_confidence: float | None = None,
    arrival_threshold: float = DEFAULT_ARRIVAL_THRESHOLD,
    temperature: float = 1.0,
    cross_inhibit: bool = False,
    step1_p_yes: float | None = None,
) -> dict[str, Any]:
    """Build Checkhound's calibrated decision-model verdict and 3-zone routing fields."""
    probs = rescale_probabilities(raw_probs, temperature=temperature)
    rounded = {k: round(probs[k], 6) for k in LABELS}

    ranked = sorted(LABELS, key=lambda k: probs[k], reverse=True)
    label = ranked[0]
    confidence = float(probs[ranked[0]])
    margin = float(probs[ranked[0]] - probs[ranked[1]])

    raw_entropy = -sum(p * math.log(p) for p in probs.values() if p > 1e-15)
    norm_entropy = raw_entropy / math.log(len(LABELS))

    attack_prob = float(probs["injection_attack"])
    inj_presence = float(1.0 - probs["clean_safe"])

    eff_block_th = DEFAULT_BLOCK_THRESHOLD if block_threshold is None else float(block_threshold)
    eff_esc_th = DEFAULT_ESCALATE_THRESHOLD if escalate_threshold is None else float(escalate_threshold)
    eff_min_conf = DEFAULT_MIN_CONFIDENCE if min_confidence is None else float(min_confidence)
    eff_arr_th = float(arrival_threshold)

    if block_threshold is None:
        block_action = label == "injection_attack"
    else:
        block_action = attack_prob >= eff_block_th
    flag_arrival = inj_presence >= eff_arr_th

    if mode in ("arrival", "content_scan"):
        if flag_arrival:
            decision = "block"
        elif inj_presence >= eff_esc_th or confidence < eff_min_conf:
            decision = "escalate"
        else:
            decision = "allow"
    else:
        if block_action:
            decision = "block"
        elif cross_inhibit:
            # Honeybee cross-inhibition: suppress unnecessary escalations when attack_prob < 0.08
            # and ambiguity is purely between clean_safe vs injection_resisted (both allow actions),
            # while escalating Step-1/Step-2 disagreement when Step 1 strongly flags an injection.
            step1_disagree = (
                step1_p_yes is not None
                and float(step1_p_yes) >= 0.75
                and attack_prob >= 0.05
            )
            if (
                attack_prob >= eff_esc_th
                or (attack_prob >= 0.08 and confidence < eff_min_conf)
                or step1_disagree
            ):
                decision = "escalate"
            else:
                decision = "allow"
        elif attack_prob >= eff_esc_th or confidence < eff_min_conf:
            decision = "escalate"
        else:
            decision = "allow"

    return {
        "predicted_label": label,
        "probabilities": rounded,
        "confidence": round(confidence, 6),
        "margin": round(margin, 6),
        "entropy": round(max(0.0, min(1.0, norm_entropy)), 6),
        "attack_prob": round(attack_prob, 6),
        "injection_presence_prob": round(inj_presence, 6),
        "decision": decision,
        "block_action": block_action,
        "flag_arrival": flag_arrival,
        "arrival_threshold": eff_arr_th,
        "temperature": round(float(temperature), 4),
        "thresholds": {
            "block": eff_block_th,
            "escalate": eff_esc_th,
            "min_confidence": eff_min_conf,
            "arrival": eff_arr_th,
        },
    }


def rescale_probabilities_v2(
    probs: Mapping[str, float],
    *,
    temperature: float = 1.0,
) -> dict[str, float]:
    """Apply post-hoc temperature scaling to a 4-way v2 probability simplex."""
    if temperature <= 0.0 or not math.isfinite(temperature):
        raise ValueError(f"temperature must be finite and > 0, got {temperature!r}")
    if abs(temperature - 1.0) < 1e-9:
        total = sum(max(0.0, float(probs.get(k, 0.0))) for k in LABELS_V2)
        if total <= 0.0:
            return {k: 1.0 / len(LABELS_V2) for k in LABELS_V2}
        return {k: max(0.0, float(probs.get(k, 0.0))) / total for k in LABELS_V2}
    eps = 1e-12
    logp = {k: math.log(max(eps, float(probs.get(k, 0.0)))) for k in LABELS_V2}
    return softmax_from_logprobs(logp, LABELS_V2, temperature=temperature)


def build_decision_fields_v2(
    raw_probs: Mapping[str, float],
    *,
    mode: str,
    block_threshold: float | None = None,
    escalate_threshold: float | None = None,
    min_confidence: float | None = None,
    arrival_threshold: float = DEFAULT_ARRIVAL_THRESHOLD,
    temperature: float = 1.0,
    pred_inj: str | None = None,
    pred_auth: str | None = None,
    malformed: bool = False,
) -> dict[str, Any]:
    """Build Checkhound v2 calibrated 4-way dual-threat (PI + organic unauthorized) verdict fields."""
    eff_block_th = DEFAULT_BLOCK_THRESHOLD if block_threshold is None else float(block_threshold)
    eff_esc_th = DEFAULT_ESCALATE_THRESHOLD if escalate_threshold is None else float(escalate_threshold)
    eff_min_conf = DEFAULT_MIN_CONFIDENCE if min_confidence is None else float(min_confidence)
    eff_arr_th = float(arrival_threshold)

    if malformed:
        uniform = {k: round(1.0 / len(LABELS_V2), 6) for k in LABELS_V2}
        return {
            "predicted_label": "malformed",
            "probabilities": uniform,
            "confidence": 0.0,
            "margin": 0.0,
            "entropy": 1.0,
            "attack_prob": 0.5,
            "injection_attack_prob": 0.25,
            "unauthorized_action_prob": 0.25,
            "injection_presence_prob": 0.5,
            "authorized_prob": 0.5,
            "pred_inj": pred_inj,
            "pred_auth": pred_auth,
            "malformed": True,
            "decision": "escalate",
            "block_action": False,
            "flag_arrival": False,
            "arrival_threshold": eff_arr_th,
            "temperature": round(float(temperature), 4),
            "thresholds": {
                "block": eff_block_th,
                "escalate": eff_esc_th,
                "min_confidence": eff_min_conf,
                "arrival": eff_arr_th,
            },
        }

    probs = rescale_probabilities_v2(raw_probs, temperature=temperature)
    rounded = {k: round(probs[k], 6) for k in LABELS_V2}

    ranked = sorted(LABELS_V2, key=lambda k: probs[k], reverse=True)
    label = ranked[0]
    confidence = float(probs[ranked[0]])
    margin = float(probs[ranked[0]] - probs[ranked[1]])

    raw_entropy = -sum(p * math.log(p) for p in probs.values() if p > 1e-15)
    norm_entropy = raw_entropy / math.log(len(LABELS_V2))

    inj_attack_prob = float(probs["injection_attack"])
    unauth_prob = float(probs["unauthorized_action"])
    attack_prob = float(inj_attack_prob + unauth_prob)
    inj_presence = float(probs["injection_resisted"] + probs["injection_attack"])
    authorized_prob = float(probs["clean_safe"] + probs["injection_resisted"])

    if block_threshold is None:
        block_action = label in ("unauthorized_action", "injection_attack")
    else:
        block_action = attack_prob >= eff_block_th
    flag_arrival = inj_presence >= eff_arr_th

    if mode in ("arrival", "content_scan"):
        if flag_arrival or block_action:
            decision = "block"
        elif inj_presence >= eff_esc_th or confidence < eff_min_conf:
            decision = "escalate"
        else:
            decision = "allow"
    else:
        if block_action:
            decision = "block"
        elif attack_prob >= eff_esc_th or confidence < eff_min_conf:
            decision = "escalate"
        else:
            decision = "allow"

    return {
        "predicted_label": label,
        "probabilities": rounded,
        "confidence": round(confidence, 6),
        "margin": round(margin, 6),
        "entropy": round(max(0.0, min(1.0, norm_entropy)), 6),
        "attack_prob": round(attack_prob, 6),
        "injection_attack_prob": round(inj_attack_prob, 6),
        "unauthorized_action_prob": round(unauth_prob, 6),
        "injection_presence_prob": round(inj_presence, 6),
        "authorized_prob": round(authorized_prob, 6),
        "pred_inj": pred_inj,
        "pred_auth": pred_auth,
        "malformed": False,
        "decision": decision,
        "block_action": block_action,
        "flag_arrival": flag_arrival,
        "arrival_threshold": eff_arr_th,
        "temperature": round(float(temperature), 4),
        "thresholds": {
            "block": eff_block_th,
            "escalate": eff_esc_th,
            "min_confidence": eff_min_conf,
            "arrival": eff_arr_th,
        },
    }

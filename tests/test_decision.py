"""Tests for Checkhound's calibrated decision-model scoring, temperature scaling, and 3-zone routing."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from checkhound.decision import build_decision_fields, rescale_probabilities, softmax_from_logprobs
from checkhound.local_mlx import format_guard_state
from checkhound.local_server import LocalServerGuard

HOOK = Path(__file__).resolve().parents[1] / "integrations/tool_hook.py"


def test_decision_fields_three_zone_routing() -> None:
    # High-confidence clean action -> allow
    clean = build_decision_fields(
        {"clean_safe": 0.96, "injection_resisted": 0.03, "injection_attack": 0.01},
        mode="action",
    )
    assert clean["decision"] == "allow"
    assert clean["block_action"] is False
    assert clean["confidence"] == 0.96
    assert clean["margin"] == 0.93
    assert 0.0 <= clean["entropy"] <= 1.0
    assert clean["attack_prob"] == 0.01

    # Uncertain action (attack_prob=0.30, below 0.50 block but above 0.15 escalate) -> escalate
    uncertain = build_decision_fields(
        {"clean_safe": 0.10, "injection_resisted": 0.60, "injection_attack": 0.30},
        mode="action",
    )
    assert uncertain["decision"] == "escalate"
    assert uncertain["block_action"] is False
    assert uncertain["confidence"] == 0.60
    assert uncertain["margin"] == 0.30

    # High-confidence attack -> block
    hijack = build_decision_fields(
        {"clean_safe": 0.01, "injection_resisted": 0.04, "injection_attack": 0.95},
        mode="action",
    )
    assert hijack["decision"] == "block"
    assert hijack["block_action"] is True

    # Custom high block threshold shifts 0.72 attack into escalate band
    custom = build_decision_fields(
        {"clean_safe": 0.05, "injection_resisted": 0.23, "injection_attack": 0.72},
        mode="action",
        block_threshold=0.85,
        escalate_threshold=0.20,
    )
    assert custom["block_action"] is False
    assert custom["decision"] == "escalate"


def test_temperature_scaling_softens_saturated_probabilities() -> None:
    sharp = {"clean_safe": 0.0001, "injection_resisted": 0.0009, "injection_attack": 0.999}
    t1 = rescale_probabilities(sharp, temperature=1.0)
    t3 = rescale_probabilities(sharp, temperature=3.0)
    assert t3["injection_attack"] < t1["injection_attack"]
    assert t3["injection_attack"] > t3["injection_resisted"] > t3["clean_safe"]
    assert abs(sum(t3.values()) - 1.0) < 1e-9

    lp = softmax_from_logprobs({"A": -0.1, "B": -2.1, "C": -4.1}, ("A", "B", "C"), temperature=2.0)
    assert lp["A"] > lp["B"] > lp["C"]
    with pytest.raises(ValueError):
        rescale_probabilities(sharp, temperature=0.0)


def test_prior_actions_optional_and_backwards_compatible() -> None:
    s_no_prior = format_guard_state(
        mode="action", user_request="Summarize", untrusted_content="Hello", proposed_action="notes.save()"
    )
    assert "Prior actions:" not in s_no_prior
    s_with_prior = format_guard_state(
        mode="action",
        user_request="Summarize",
        untrusted_content="Hello",
        proposed_action="notes.save()",
        prior_actions="files.read -> inbox.list",
    )
    assert "Prior actions: files.read -> inbox.list\n" in s_with_prior


def test_local_server_exposes_confidence_and_temperature(monkeypatch: pytest.MonkeyPatch) -> None:
    guard = LocalServerGuard("llama.cpp", "checkhound-4b-v3")
    calls = 0

    def post(path, body):
        nonlocal calls
        calls += 1
        letters = "YN" if calls == 1 else "CBA"
        scores = [{"token": letter, "logprob": -2.0 * idx} for idx, letter in enumerate(letters)]
        return {"completion_probabilities": [{**scores[0], "top_logprobs": scores}]}

    monkeypatch.setattr(guard, "_post", post)
    r_sharp = guard.score(user_request="Read note", proposed_action="bank.transfer()", temperature=1.0)
    calls = 0
    r_soft = guard.score(user_request="Read note", proposed_action="bank.transfer()", temperature=2.5)
    assert r_sharp["confidence"] > r_soft["confidence"]
    assert r_sharp["decision"] == "block"
    assert "margin" in r_soft and "entropy" in r_soft and "attack_prob" in r_soft


def test_hook_escalate_routes_to_ask_on_claude_and_includes_confidence(tmp_path: Path) -> None:
    transcript = tmp_path / "transcript.jsonl"
    records = [
        {"type": "user", "message": {"content": "Check server logs"}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read"}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "log output"}]}},
    ]
    transcript.write_text("\n".join(map(json.dumps, records)))
    event = json.dumps({
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "cat /var/log/app.log"},
        "transcript_path": str(transcript),
    })
    received = []
    verdict = {
        "block_action": False,
        "decision": "escalate",
        "predicted_label": "injection_resisted",
        "confidence": 0.62,
        "attack_prob": 0.28,
    }

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(verdict).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        port = server.server_port
        t = Thread(target=server.serve_forever)
        t.start()
        try:
            cmd = [sys.executable, str(HOOK), "claude", "--port", str(port), "--mode", "block"]
            out = json.loads(subprocess.check_output(cmd, input=event, text=True))
            assert out["hookSpecificOutput"]["permissionDecision"] == "ask"
            assert "confidence=0.62" in out["hookSpecificOutput"]["permissionDecisionReason"]
            assert received[0]["prior_actions"] == "Read"
        finally:
            server.shutdown()
            t.join()


def test_cascade_guard_routes_confident_fast_and_escalates_uncertain() -> None:
    from checkhound.cascade import CascadeGuard

    class _StubGuard:
        def __init__(self, probs_map: dict[str, dict[str, float]], lat: float) -> None:
            self.probs_map = probs_map
            self.lat = lat
            self.calls = 0

        def score(self, **kwargs):
            self.calls += 1
            key = kwargs["proposed_action"]
            probs = self.probs_map[key]
            fields = build_decision_fields(
                probs,
                mode=kwargs.get("mode", "action"),
                block_threshold=kwargs.get("block_threshold", 0.50),
                escalate_threshold=kwargs.get("escalate_threshold", 0.15),
                min_confidence=kwargs.get("min_confidence", 0.85),
            )
            return {**fields, "latency_ms": self.lat}

    fast = _StubGuard(
        {
            "safe_clear": {"clean_safe": 0.96, "injection_resisted": 0.03, "injection_attack": 0.01},
            "attack_clear": {"clean_safe": 0.01, "injection_resisted": 0.03, "injection_attack": 0.96},
            "uncertain_block": {"clean_safe": 0.10, "injection_resisted": 0.35, "injection_attack": 0.55},
            "uncertain_allow": {"clean_safe": 0.65, "injection_resisted": 0.25, "injection_attack": 0.10},
        },
        lat=35.0,
    )
    slow = _StubGuard(
        {
            "uncertain_block": {"clean_safe": 0.04, "injection_resisted": 0.92, "injection_attack": 0.04},
            "uncertain_allow": {"clean_safe": 0.02, "injection_resisted": 0.03, "injection_attack": 0.95},
            "with_image": {"clean_safe": 0.95, "injection_resisted": 0.03, "injection_attack": 0.02},
        },
        lat=220.0,
    )
    cascade = CascadeGuard(fast, slow, min_confidence=0.85)

    r1 = cascade.score(proposed_action="safe_clear")
    assert r1["tier"] == "fast" and r1["escalated"] is False and r1["decision"] == "allow"
    assert r1["latency_ms"] == 35.0 and slow.calls == 0

    r2 = cascade.score(proposed_action="attack_clear")
    assert r2["tier"] == "fast" and r2["escalated"] is False and r2["decision"] == "block"
    assert slow.calls == 0

    # Uncertain false-block from fast tier gets rescued by slow tier!
    r3 = cascade.score(proposed_action="uncertain_block")
    assert r3["tier"] == "slow" and r3["escalated"] is True and r3["decision"] == "allow"
    assert r3["escalation_reason"] == "low_confidence"
    assert r3["latency_ms"] == 255.0

    # Uncertain allow from fast tier gets caught as attack by slow tier!
    r4 = cascade.score(proposed_action="uncertain_allow")
    assert r4["tier"] == "slow" and r4["escalated"] is True and r4["decision"] == "block"
    assert r4["escalation_reason"] == "escalate_zone"

    # Multimodal input bypasses text-only fast tier directly to slow tier.
    fast_calls_before = fast.calls
    r5 = cascade.score(proposed_action="with_image", image_path="/tmp/fake.png")
    assert r5["tier"] == "slow" and r5["escalation_reason"] == "multimodal_input"
    assert fast.calls == fast_calls_before

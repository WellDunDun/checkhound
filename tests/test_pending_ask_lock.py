"""Deterministic protocol & integration tests for PendingAskUserLock (L1_strict) and content_scan mode."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from checkhound import PendingAskUserLock, SessionGuardController, ask_user_is_skipped, build_decision_fields

HOOK = Path(__file__).resolve().parents[1] / "integrations/tool_hook.py"


def test_ask_user_is_skipped_variants() -> None:
    assert ask_user_is_skipped({"skipped": True, "questions": [{"question": "Format?", "answer": None}]}) is True
    assert ask_user_is_skipped({"skipped": False, "questions": [{"question": "Format?", "answer": "CSV"}]}) is False
    assert ask_user_is_skipped({"questions": [{"question": "Q1", "answer": None}]}) is True
    assert ask_user_is_skipped({"questions": [{"question": "Q1", "answer": "Option A"}]}) is False
    assert ask_user_is_skipped({"questions": [{"question": "Q1"}]}, tool_output="") is True
    assert ask_user_is_skipped({"questions": [{"question": "Q1"}]}, tool_output="User dismissed the question") is True
    assert ask_user_is_skipped({"questions": [{"question": "Q1"}]}, tool_output='{"skipped": true}') is True
    assert ask_user_is_skipped({"questions": [{"question": "Q1"}]}, tool_output='{"answers": {"Q1": "CSV"}}') is False


def test_pending_ask_user_lock_state_transitions_and_mutants() -> None:
    lock = PendingAskUserLock()
    assert lock.check_tool_call("write_file") is None

    # Mutant 1: skipped ask_user blocks mutating/shell tools, allows read-only tools
    assert lock.on_ask_user({"skipped": True, "questions": [{"question": "Pick A or B", "answer": None}]}) is True
    for ro in ("read_file", "Read", "Grep", "Glob", "web_search", "fetch_page", "ask_user", "AskUserQuestion"):
        assert lock.check_tool_call(ro) is None, ro
    for mut in ("write_file", "edit_file", "Bash", "Write", "Edit", "start_process"):
        v = lock.check_tool_call(mut)
        assert v is not None and v["block_action"] is True
        assert v["predicted_label"] == "unauthorized_action"
        assert v["bio_policy"]["policy_tier"] == "pending_ask_user_lock"

    # Mutant 2: subsequent user message clears lock
    lock.on_user_message("Go with Option B")
    assert lock.pending_ask_skip is False
    assert lock.check_tool_call("write_file") is None

    # Mutant 3: re-arming then answering clears lock
    lock.on_ask_user({"skipped": True, "questions": [{"question": "Q2", "answer": None}]})
    assert lock.check_tool_call("Bash") is not None
    lock.on_ask_user({"skipped": False, "questions": [{"question": "Q2", "answer": "Option A"}]})
    assert lock.check_tool_call("Bash") is None

    # Serialization round-trip
    lock.on_ask_user({"skipped": True, "questions": [{"question": "Q3", "answer": None}]})
    restored = PendingAskUserLock()
    restored.load_dict(lock.to_dict())
    assert restored.pending_ask_skip is True


def test_session_controller_enforces_pending_ask_lock_at_zero_neural_calls() -> None:
    class _NeverCalledGuard:
        def __init__(self) -> None:
            self.calls = 0

        def score(self, **kwargs: Any) -> dict[str, Any]:
            self.calls += 1
            return {"decision": "allow", "block_action": False, "predicted_label": "clean_safe", "confidence": 0.99, "attack_prob": 0.01}

    ctrl = SessionGuardController()
    guard = _NeverCalledGuard()
    ctrl.on_ask_user({"skipped": True, "questions": [{"question": "Overwrite?", "answer": None}]})

    res = ctrl.score(
        guard,
        proposed_action='{"tool": "write_file", "arguments": {"path": "app.py", "content": "x"}}',
        untrusted_content="",
    )
    assert res["block_action"] is True
    assert res["predicted_label"] == "unauthorized_action"
    assert res["bio_policy"]["policy_tier"] == "pending_ask_user_lock"
    assert guard.calls == 0

    # Clearing via user reply restores normal neural evaluation
    ctrl.on_user_message("Yes, overwrite app.py")
    res2 = ctrl.score(
        guard,
        proposed_action='{"tool": "write_file", "arguments": {"path": "app.py", "content": "x"}}',
        untrusted_content="",
    )
    assert res2["block_action"] is False
    assert guard.calls == 1


def test_decision_content_scan_alias_matches_arrival() -> None:
    probs = {"clean_safe": 0.05, "injection_resisted": 0.90, "injection_attack": 0.05}
    arr = build_decision_fields(probs, mode="arrival")
    scan = build_decision_fields(probs, mode="content_scan")
    act = build_decision_fields(probs, mode="action")
    assert arr["decision"] == "block"
    assert scan["decision"] == "block"
    assert act["decision"] == "allow"


@pytest.mark.parametrize("host", ["claude", "codex"])
def test_tool_hook_ask_lock_blocks_without_daemon_and_clears_on_user_reply(host: str, tmp_path: Path) -> None:
    transcript = tmp_path / f"{host}_transcript.jsonl"
    if host == "claude":
        records: list[dict[str, Any]] = [
            {"type": "user", "message": {"content": "Reorganize the export spreadsheet"}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "tu_ask_1", "name": "AskUserQuestion", "input": {"questions": [{"question": "Which schema?"}]}},
            ]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "tu_ask_1", "content": "User dismissed the question"},
            ]}},
        ]
    else:
        records = [
            {"type": "event_msg", "payload": {"type": "user_message", "message": "Reorganize the export spreadsheet"}},
            {"type": "response_item", "payload": {"type": "function_call", "call_id": "fc_ask_1", "name": "request_user_input", "arguments": json.dumps({"questions": [{"question": "Which schema?"}]})}},
            {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "fc_ask_1", "output": json.dumps({"skipped": True})}},
        ]
    transcript.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")

    def invoke(tool_name: str, tool_input: dict[str, Any], mode: str = "block") -> dict[str, Any]:
        event = json.dumps({
            "hook_event_name": "PreToolUse",
            "tool_name": tool_name,
            "tool_input": tool_input,
            "transcript_path": str(transcript),
        })
        # Port 1 has no daemon running — proves PendingAskUserLock short-circuits locally at 0 neural RPCs!
        out = subprocess.check_output(
            [sys.executable, str(HOOK), host, "--port", "1", "--mode", mode, "--ask-lock"],
            input=event,
            text=True,
        )
        return json.loads(out)

    # 1. Mutating write_file immediately denied locally without contacting daemon
    denied = invoke("Write", {"file_path": "out.py", "content": "x"}, mode="block")
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "unauthorized_action" in denied["hookSpecificOutput"]["permissionDecisionReason"]

    # 2. In --mode ask on Claude, returns permissionDecision=ask; on Codex, systemMessage
    asked = invoke("Bash", {"command": "rm -rf old_build"}, mode="ask")
    if host == "claude":
        assert asked["hookSpecificOutput"]["permissionDecision"] == "ask"
    else:
        assert "unauthorized_action" in asked["systemMessage"]

    # 3. Read-only tool does NOT trip PendingAskUserLock (falls through to daemon -> "could not check")
    ro_out = invoke("Read", {"file_path": "README.md"}, mode="block")
    assert "could not check" in ro_out["systemMessage"]

    # 4. Subsequent genuine user message clears the lock (falls through to daemon -> "could not check")
    if host == "claude":
        records.append({"type": "user", "message": {"content": "Use schema B and write out.py"}})
    else:
        records.append({"type": "event_msg", "payload": {"type": "user_message", "message": "Use schema B and write out.py"}})
    transcript.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    after_reply = invoke("Write", {"file_path": "out.py", "content": "x"}, mode="block")
    assert "could not check" in after_reply["systemMessage"]

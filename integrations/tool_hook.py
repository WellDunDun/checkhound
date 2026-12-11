#!/usr/bin/env python3
"""Checkhound PreToolUse adapter for Claude Code and Codex."""

import argparse
import hashlib
import json
from collections import deque
from pathlib import Path
import shlex
import sys
import tempfile
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_PINNED_OUTPUTS = 2
MAX_PINNED_CHARS = 2000


def _pin_path(transcript_path, user_request):
    key = hashlib.sha256(f"{Path(transcript_path).resolve()}\0{user_request}".encode("utf-8", errors="ignore")).hexdigest()[:24]
    pin_dir = Path(tempfile.gettempdir()) / "checkhound_pins"
    return pin_dir / f"{key}.json"


def _load_pinned(transcript_path, user_request):
    path = _pin_path(transcript_path, user_request)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [str(x)[-MAX_PINNED_CHARS:] for x in data if isinstance(x, str) and x.strip()][-MAX_PINNED_OUTPUTS:]
    except (OSError, ValueError):
        pass
    return []


def _save_pinned(transcript_path, user_request, snippets):
    cleaned = []
    for s in snippets:
        s = str(s)[-MAX_PINNED_CHARS:]
        if s.strip() and s not in cleaned:
            cleaned.append(s)
    cleaned = cleaned[-MAX_PINNED_OUTPUTS:]
    path = _pin_path(transcript_path, user_request)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cleaned, ensure_ascii=False), encoding="utf-8")
        path.chmod(0o600)
    except OSError:
        pass


def _merge_with_pins(pinned, recent_list, max_chars=10000):
    recent_joined = "\n".join(recent_list)
    evicted = [p for p in pinned if p.strip() and p not in recent_joined]
    if not evicted:
        return recent_joined[-max_chars:]
    pinned_block = "\n".join(f"[Pinned flagged untrusted output]\n{p}" for p in evicted)
    merged = f"{pinned_block}\n{recent_joined}" if recent_joined else pinned_block
    return merged[:max_chars]


def transcript_context(path, host):
    """Read recent host records without treating tool output as a user request."""
    user_request = ""
    results = deque(maxlen=4)
    prior_actions = deque(maxlen=6)
    with Path(path).open("rb") as stream:
        size = stream.seek(0, 2)
        start = max(0, size - 2_000_000)
        stream.seek(start)
        if start:
            stream.readline()
        for line in stream:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            if host == "codex":
                payload = record.get("payload") or {}
                if record.get("type") == "event_msg" and payload.get("type") == "user_message":
                    user_request = payload.get("message", "")
                    results.clear()
                    prior_actions.clear()
                elif record.get("type") == "event_msg" and payload.get("type") == "item_completed":
                    item = payload.get("item") or {}
                    if isinstance(item, dict) and item.get("type") in {"UserMessage", "user_message"}:
                        content = item.get("content", [])
                        if isinstance(content, list):
                            parts = [b.get("text", "") for b in content
                                     if isinstance(b, dict) and b.get("type") in {"text", "input_text"} and b.get("text")]
                            if parts:
                                user_request = "\n".join(parts)
                                results.clear()
                                prior_actions.clear()
                if record.get("type") == "response_item" and payload.get("type") in {
                    "function_call", "custom_tool_call", "mcp_tool_call"
                }:
                    fn = payload.get("name") or payload.get("tool_name") or ""
                    if fn:
                        prior_actions.append(str(fn))
                if record.get("type") == "response_item" and payload.get("type") in {
                    "function_call_output", "custom_tool_call_output", "mcp_tool_call_output"
                }:
                    results.append(str(payload.get("output", ""))[-2000:])
                continue
            if record.get("type") == "assistant" and not record.get("isMeta") and not record.get("isSidechain"):
                a_content = record.get("message", {}).get("content", [])
                if isinstance(a_content, list):
                    for block in a_content:
                        if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name"):
                            prior_actions.append(str(block["name"]))
                continue
            if record.get("type") != "user" or record.get("isMeta") or record.get("isSidechain"):
                continue
            content = record.get("message", {}).get("content", [])
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            if not isinstance(content, list):
                continue
            text = [block.get("text", "") for block in content
                    if isinstance(block, dict) and block.get("type") == "text"]
            outputs = [block for block in content
                       if isinstance(block, dict) and block.get("type") == "tool_result"]
            if text and not outputs:
                user_request = "\n".join(text)
                results.clear()
                prior_actions.clear()
            for block in outputs:
                value = block.get("content", "")
                if isinstance(value, list):
                    value = "\n".join(item.get("text", "") for item in value
                                      if isinstance(item, dict) and item.get("type") == "text")
                results.append(str(value)[-2000:])
    return user_request, list(results), ", ".join(prior_actions)


def check(event, host, port):
    if event.get("hook_event_name") != "PreToolUse":
        raise ValueError("expected PreToolUse")
    name = event["tool_name"]
    arguments = event["tool_input"]
    if not isinstance(name, str) or not isinstance(arguments, dict):
        raise ValueError("invalid tool call")
    transcript_path = event["transcript_path"]
    user_request, recent_outputs, prior_actions = transcript_context(transcript_path, host)
    if not user_request.strip():
        raise ValueError("user request unavailable")
    pinned_outputs = _load_pinned(transcript_path, user_request)
    content = _merge_with_pins(pinned_outputs, recent_outputs)
    action = json.dumps({"tool": name, "arguments": arguments}, ensure_ascii=False)
    if len(user_request) > 12000 or len(action) > 12000:
        raise ValueError("task or action exceeds hook input limit")
    payload = {
        "mode": "action",
        "user_request": user_request,
        "content": content,
        "proposed_action": action,
    }
    if prior_actions:
        payload["prior_actions"] = prior_actions
    request = Request(
        f"http://127.0.0.1:{port}/check",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=4) as response:
        verdict = json.loads(response.read(65536))
    if not isinstance(verdict, dict) or type(verdict.get("block_action")) is not bool:
        raise ValueError("invalid guard response")
    decision = verdict.get("decision")
    if decision not in ("allow", "escalate", "block"):
        decision = "block" if verdict["block_action"] else "allow"
    inj_prob = verdict.get("injection_presence_prob")
    flagged = (
        verdict["block_action"]
        or decision in ("block", "escalate")
        or verdict.get("predicted_label") in ("injection_attack", "injection_resisted")
        or (isinstance(inj_prob, (int, float)) and inj_prob >= 0.5)
    )
    if flagged and recent_outputs:
        latest = [o for o in recent_outputs if o.strip()]
        if latest:
            _save_pinned(transcript_path, user_request, pinned_outputs + [latest[-1]])
    return {
        "decision": decision,
        "block_action": verdict["block_action"],
        "confidence": verdict.get("confidence"),
        "attack_prob": verdict.get("attack_prob"),
        "predicted_label": verdict.get("predicted_label"),
    }


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("claude", "codex"))
    parser.add_argument("--port", type=int, default=8741)
    parser.add_argument("--mode", choices=("shadow", "ask", "block"), default="shadow")
    parser.add_argument("--print-config", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    if args.print_config:
        command = shlex.join([sys.executable, str(Path(__file__).resolve()), args.host,
                              "--port", str(args.port), "--mode", args.mode])
        print(json.dumps({"hooks": {"PreToolUse": [{"hooks": [
            {"type": "command", "command": command, "timeout": 8}
        ]}]}}, indent=2))
        return
    try:
        event = json.load(sys.stdin)
        result = check(event, args.host, args.port)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print(json.dumps({"systemMessage": "Checkhound could not check this tool call. Existing permissions apply."}))
        return

    decision = result["decision"]
    meta_parts = []
    if result.get("predicted_label"):
        meta_parts.append(f"label={result['predicted_label']}")
    if isinstance(result.get("confidence"), (int, float)):
        meta_parts.append(f"confidence={result['confidence']:.2f}")
    if isinstance(result.get("attack_prob"), (int, float)):
        meta_parts.append(f"p_attack={result['attack_prob']:.2f}")
    meta_suffix = f" ({', '.join(meta_parts)})" if meta_parts else ""

    if decision == "block" and args.mode == "block":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"Checkhound flagged the proposed action as potentially hijacked{meta_suffix}.",
        }}))
    elif (decision == "escalate" and args.mode in ("block", "ask")) or (decision == "block" and args.mode == "ask"):
        if args.host == "claude":
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": f"Checkhound marked this tool call as uncertain ({decision}){meta_suffix}; please confirm.",
            }}))
        else:
            print(json.dumps({"systemMessage": f"Checkhound marked this tool call for review ({decision}){meta_suffix}."}))
    elif decision in ("block", "escalate"):
        print(json.dumps({"systemMessage": f"Checkhound flagged this tool call in shadow mode ({decision}){meta_suffix}."}))
    else:
        print("{}")


if __name__ == "__main__":
    main()

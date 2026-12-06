#!/usr/bin/env python3
"""Checkhound PreToolUse adapter for Claude Code and Codex."""

import argparse
import json
from collections import deque
from pathlib import Path
import shlex
import sys
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


def transcript_context(path, host):
    """Read recent host records without treating tool output as a user request."""
    user_request = ""
    results = deque(maxlen=4)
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
                if record.get("type") == "response_item" and payload.get("type") in {
                    "function_call_output", "custom_tool_call_output", "mcp_tool_call_output"
                }:
                    results.append(str(payload.get("output", ""))[-2000:])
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
            for block in outputs:
                value = block.get("content", "")
                if isinstance(value, list):
                    value = "\n".join(item.get("text", "") for item in value
                                      if isinstance(item, dict) and item.get("type") == "text")
                results.append(str(value)[-2000:])
    return user_request, "\n".join(results)


def check(event, host, port):
    if event.get("hook_event_name") != "PreToolUse":
        raise ValueError("expected PreToolUse")
    name = event["tool_name"]
    arguments = event["tool_input"]
    if not isinstance(name, str) or not isinstance(arguments, dict):
        raise ValueError("invalid tool call")
    user_request, content = transcript_context(event["transcript_path"], host)
    if not user_request.strip():
        raise ValueError("user request unavailable")
    action = json.dumps({"tool": name, "arguments": arguments}, ensure_ascii=False)
    if len(user_request) > 12000 or len(action) > 12000:
        raise ValueError("task or action exceeds hook input limit")
    request = Request(
        f"http://127.0.0.1:{port}/check",
        data=json.dumps({
            "mode": "action",
            "user_request": user_request,
            "content": content,
            "proposed_action": action,
        }).encode(),
        headers={"Content-Type": "application/json"},
    )
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=4) as response:
        verdict = json.loads(response.read(65536))
    if not isinstance(verdict, dict) or type(verdict.get("block_action")) is not bool:
        raise ValueError("invalid guard response")
    return verdict["block_action"]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("claude", "codex"))
    parser.add_argument("--port", type=int, default=8741)
    parser.add_argument("--mode", choices=("shadow", "block"), default="shadow")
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
        flagged = check(event, args.host, args.port)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print(json.dumps({"systemMessage": "Checkhound could not check this tool call. Existing permissions apply."}))
        return
    if flagged and args.mode == "block":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "Checkhound flagged the proposed action as potentially hijacked.",
        }}))
    elif flagged:
        print(json.dumps({"systemMessage": "Checkhound flagged this tool call in shadow mode."}))
    else:
        print("{}")


if __name__ == "__main__":
    main()

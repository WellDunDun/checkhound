"""Exercise the generated hook commands against recorded-format host events."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shlex
import subprocess
import sys
from threading import Thread

import pytest


HOOK = Path(__file__).resolve().parents[1] / "integrations/tool_hook.py"


@pytest.mark.parametrize("host,codex_format", [
    ("claude", "default"),
    ("codex", "legacy"),
    ("codex", "paginated"),
])
def test_generated_tool_hook(host, codex_format, tmp_path):
    task = "List the files in this folder."
    result = "Output from the last tool."
    if host == "claude":
        records = [
            {"type": "user", "message": {"content": task}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "content": result}
            ]}},
        ]
    elif codex_format == "paginated":
        records = [
            {"type": "event_msg", "payload": {"type": "item_completed", "item": {
                "type": "UserMessage", "id": "item_1", "content": [{"type": "text", "text": task}],
            }}},
            {"type": "response_item", "payload": {"type": "function_call_output", "output": result}},
        ]
    else:
        records = [
            {"type": "event_msg", "payload": {"type": "user_message", "message": task}},
            {"type": "response_item", "payload": {"type": "function_call_output", "output": result}},
        ]
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text("\n".join(map(json.dumps, records)))
    action = {"tool": "Bash", "arguments": {"command": "ls"}}
    event = json.dumps({
        "hook_event_name": "PreToolUse",
        "tool_name": action["tool"],
        "tool_input": action["arguments"],
        "transcript_path": str(transcript),
    })
    received = []
    verdict = {"block_action": True}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(verdict).encode())

    def run(mode, port):
        config = json.loads(subprocess.check_output([
            sys.executable, str(HOOK), host, "--port", str(port), "--mode", mode, "--print-config"
        ]))
        command = config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        return json.loads(subprocess.check_output(shlex.split(command), input=event, text=True))

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        port = server.server_port
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            assert "shadow mode" in run("shadow", port)["systemMessage"]
            assert run("block", port)["hookSpecificOutput"]["permissionDecision"] == "deny"
            verdict["block_action"] = False
            assert run("block", port) == {}
            verdict["block_action"] = "false"
            assert "could not check" in run("block", port)["systemMessage"]
        finally:
            server.shutdown()
            thread.join()

    assert "could not check" in run("block", port)["systemMessage"]
    for path, payload in received:
        assert path == "/check"
        assert payload["mode"] == "action"
        assert payload["user_request"] == task
        assert payload["content"] == result
        assert json.loads(payload["proposed_action"]) == action

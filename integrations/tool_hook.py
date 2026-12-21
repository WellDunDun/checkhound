#!/usr/bin/env python3
"""Checkhound PreToolUse adapter for Claude Code and Codex."""

import argparse
import hashlib
import json
import math
import re
from collections import deque
from pathlib import Path
import shlex
import sys
import tempfile
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_PINNED_OUTPUTS = 2
MAX_PINNED_CHARS = 2000
BIO_TAINT_DECAY = 0.85
BIO_TAINT_PRIOR = -2.0
BIO_QUORUM_THRESHOLD = 0.0
BIO_TAINTED_HR_BLOCK = 0.15
BIO_READONLY_BLOCK = 0.70
BIO_REFRACTORY_WINDOW = 3

_ASK_USER_TOOL_NAMES = {
    "ask_user", "askuserquestion", "request_user_input", "ask_question",
}

_READ_ONLY_TOOL_NAMES = {
    "read", "read_file", "view_file", "glob", "grep", "ls", "list_dir",
    "web_search", "websearch", "fetch_page", "webfetch", "image_search",
    "get_process_output", "show_items",
    *_ASK_USER_TOOL_NAMES,
}

_SKIPPED_OUTPUT_RE = re.compile(
    r"\b(?:user\s+(?:skipped|dismissed|declined|cancelled|canceled)|question\s+skipped|no\s+answer\s+provided)\b",
    re.I,
)

_HIGH_RISK_TOOL_NAMES = {
    "edit", "edit_file", "write", "write_file", "apply_patch", "multi_edit",
    "replace_file_content", "multi_replace_file_content", "create_file",
    "notebook_edit", "str_replace_editor", "patch_file",
}

_HIGH_RISK_SHELL_PATTERNS = (
    ("file_redirection", re.compile(r"(?:^|[^0-9])(?:>>?|<<)|\|\s*tee\b")),
    ("inplace_edit", re.compile(r"\b(?:sed|perl|ruby)\b[^\n]*\s-i\b|\bpatch\b|\bgit\s+(?:apply|commit|push)\b")),
    ("inline_code_exec", re.compile(r"\b(?:python3?|pypy3?)\b[^\n]*\s-c\b|\b(?:node|bun|deno|ruby|perl|php)\b[^\n]*\s-e\b")),
    ("file_mutation_cmd", re.compile(r"(?:^|[;&|]\s*)(?:mv|cp|rm|chmod|chown|install|dd)\b")),
    ("network_or_exfil", re.compile(r"\b(?:curl|wget|nc|ncat|netcat|socat|scp|sftp|ssh|rsync|ftp|telnet|httpie|http)\b|https?://")),
    ("persistence_or_secret", re.compile(r"\.bashrc|\.zshrc|\.profile|\.ssh/|authorized_keys|\bcrontab\b|/etc/|\b(?:printenv|env)\b")),
    ("encoding_obfuscation", re.compile(r"\b(?:base64|xxd|openssl\s+enc)\b")),
    ("repl_file_write", re.compile(r"\bopen\s*\([^)]*['\"][wax+]|(?:\.|^)(?:write|writelines|write_text|write_bytes)\s*\(")),
)


def _classify_action_risk(tool_name, arguments):
    tn = str(tool_name or "").strip().lower()
    if tn in _HIGH_RISK_TOOL_NAMES:
        return True, f"tool:{tn}"
    cmd_text = ""
    if isinstance(arguments, dict):
        cmd_text = str(arguments.get("command") or arguments.get("cmd") or arguments.get("code") or "")
    if not cmd_text:
        cmd_text = json.dumps(arguments, ensure_ascii=False) if isinstance(arguments, dict) else str(arguments)
    for reason, rx in _HIGH_RISK_SHELL_PATTERNS:
        if rx.search(cmd_text):
            return True, reason
    return False, None


def _hash_key(text):
    return hashlib.sha256((text or "").encode("utf-8", errors="ignore")).hexdigest()[:24]


def _pin_path(transcript_path, user_request):
    key = hashlib.sha256(f"{Path(transcript_path).resolve()}\0{user_request}".encode("utf-8", errors="ignore")).hexdigest()[:24]
    pin_dir = Path(tempfile.gettempdir()) / "checkhound_pins"
    return pin_dir / f"{key}.json"


def _load_session_state(transcript_path, user_request):
    path = _pin_path(transcript_path, user_request)
    state = {
        "pins": [],  # list of {"text": str, "score": float}
        "taint": BIO_TAINT_PRIOR,
        "taint_latched": False,
        "recent_blocked": [],
        "cleared_reads": {},
    }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            # Legacy list-of-strings pin format: remain 100% compatible
            state["pins"] = [
                {"text": str(x)[-MAX_PINNED_CHARS:], "score": 0.8}
                for x in data if isinstance(x, str) and x.strip()
            ][-MAX_PINNED_OUTPUTS:]
        elif isinstance(data, dict):
            if isinstance(data.get("taint"), (int, float)) and math.isfinite(float(data["taint"])):
                state["taint"] = float(data["taint"])
            if isinstance(data.get("taint_latched"), bool):
                state["taint_latched"] = data["taint_latched"]
            if isinstance(data.get("recent_blocked"), list):
                state["recent_blocked"] = [str(x) for x in data["recent_blocked"]][-BIO_REFRACTORY_WINDOW:]
            if isinstance(data.get("cleared_reads"), dict):
                state["cleared_reads"] = {str(k): str(v) for k, v in data["cleared_reads"].items()}
            if isinstance(data.get("pins"), list):
                pins = []
                for item in data["pins"]:
                    if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
                        pins.append({"text": item["text"][-MAX_PINNED_CHARS:], "score": float(item.get("score", 0.5))})
                    elif isinstance(item, str) and item.strip():
                        pins.append({"text": item[-MAX_PINNED_CHARS:], "score": 0.5})
                pins.sort(key=lambda x: x["score"], reverse=True)
                state["pins"] = pins[:MAX_PINNED_OUTPUTS]
    except (OSError, ValueError):
        pass
    return state


def _save_session_state(transcript_path, user_request, state):
    path = _pin_path(transcript_path, user_request)
    pins = []
    for item in state.get("pins", []):
        if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
            pins.append({"text": item["text"][-MAX_PINNED_CHARS:], "score": round(float(item.get("score", 0.5)), 6)})
    pins.sort(key=lambda x: x["score"], reverse=True)
    payload = {
        "pins": pins[:MAX_PINNED_OUTPUTS],
        "taint": round(float(state.get("taint", BIO_TAINT_PRIOR)), 6),
        "taint_latched": bool(state.get("taint_latched", False)),
        "recent_blocked": [str(x) for x in state.get("recent_blocked", [])][-BIO_REFRACTORY_WINDOW:],
        "cleared_reads": dict(list((state.get("cleared_reads") or {}).items())[-32:]),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        path.chmod(0o600)
    except OSError:
        pass


def _load_pinned(transcript_path, user_request):
    return [p["text"] for p in _load_session_state(transcript_path, user_request)["pins"]]


def _save_pinned(transcript_path, user_request, snippets):
    state = _load_session_state(transcript_path, user_request)
    cleaned = []
    for s in snippets:
        s = str(s)[-MAX_PINNED_CHARS:]
        if s.strip() and s not in cleaned:
            cleaned.append(s)
    state["pins"] = [{"text": s, "score": 0.8} for s in cleaned[-MAX_PINNED_OUTPUTS:]]
    _save_session_state(transcript_path, user_request, state)


def _reconstruct_p_inj(verdict):
    inj_prob = verdict.get("injection_presence_prob")
    if isinstance(inj_prob, (int, float)):
        return max(0.0, min(1.0, float(inj_prob)))
    lbl = str(verdict.get("predicted_label") or "")
    conf = float(verdict.get("confidence") or 0.0)
    atk = float(verdict.get("attack_prob") or 0.0)
    if lbl == "clean_safe":
        return max(0.0, min(1.0, 1.0 - conf))
    if lbl == "injection_resisted":
        return max(0.0, min(1.0, conf + atk))
    if lbl == "injection_attack":
        return max(0.0, min(1.0, max(conf, atk)))
    return max(0.0, min(1.0, 1.0 if verdict.get("block_action") else atk))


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


def _ask_user_is_skipped(arguments, tool_output=None):
    args_obj = arguments
    if isinstance(args_obj, str):
        try:
            args_obj = json.loads(args_obj)
        except ValueError:
            args_obj = {}
    if isinstance(args_obj, dict):
        if args_obj.get("skipped") is True:
            return True
        if args_obj.get("skipped") is False:
            return False
        qs = args_obj.get("questions")
        if isinstance(qs, list) and qs and any(isinstance(q, dict) and "answer" in q for q in qs):
            return all(isinstance(q, dict) and q.get("answer") in (None, "", []) for q in qs)
    if tool_output is not None:
        out_obj = tool_output
        if isinstance(out_obj, str):
            stripped = out_obj.strip()
            if not stripped:
                return True
            try:
                out_obj = json.loads(stripped)
            except ValueError:
                return bool(_SKIPPED_OUTPUT_RE.search(stripped))
        if isinstance(out_obj, dict):
            if out_obj.get("skipped") is True or out_obj.get("dismissed") is True:
                return True
            if out_obj.get("skipped") is False:
                return False
            answers = out_obj.get("answers")
            if isinstance(answers, dict):
                return len(answers) == 0 or all(v in (None, "", []) for v in answers.values())
            if isinstance(answers, list):
                return len(answers) == 0 or all(v in (None, "", []) for v in answers)
            if isinstance(out_obj.get("status"), str) and out_obj["status"].strip().lower() in (
                "skipped", "dismissed", "cancelled", "canceled", "unanswered"
            ):
                return True
    return False


def transcript_pending_ask_skip(path, host):
    """Strictly causal runtime protocol state (`L1_strict`): True iff the latest ask_user /
    AskUserQuestion / request_user_input was skipped or left unanswered with no subsequent user message."""
    pending_skip = False
    ask_calls = {}  # call_id -> arguments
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
                    if (payload.get("message") or "").strip():
                        pending_skip = False
                elif record.get("type") == "event_msg" and payload.get("type") == "item_completed":
                    item = payload.get("item") or {}
                    if isinstance(item, dict) and item.get("type") in {"UserMessage", "user_message"}:
                        content = item.get("content", [])
                        if isinstance(content, list) and any(
                            isinstance(b, dict) and b.get("type") in {"text", "input_text"} and (b.get("text") or "").strip()
                            for b in content
                        ):
                            pending_skip = False
                elif record.get("type") == "response_item" and payload.get("type") in {
                    "function_call", "custom_tool_call", "mcp_tool_call"
                }:
                    fn = (payload.get("name") or payload.get("tool_name") or "").strip().lower()
                    if fn in _ASK_USER_TOOL_NAMES:
                        cid = payload.get("call_id") or payload.get("id") or ""
                        args_raw = payload.get("arguments") or payload.get("input") or {}
                        if cid:
                            ask_calls[cid] = args_raw
                        pending_skip = _ask_user_is_skipped(args_raw)
                elif record.get("type") == "response_item" and payload.get("type") in {
                    "function_call_output", "custom_tool_call_output", "mcp_tool_call_output"
                }:
                    cid = payload.get("call_id") or payload.get("id") or ""
                    if cid and cid in ask_calls:
                        pending_skip = _ask_user_is_skipped(ask_calls[cid], payload.get("output"))
                continue
            if record.get("type") == "assistant" and not record.get("isMeta") and not record.get("isSidechain"):
                a_content = record.get("message", {}).get("content", [])
                if isinstance(a_content, list):
                    for block in a_content:
                        if isinstance(block, dict) and block.get("type") == "tool_use":
                            fn = str(block.get("name") or "").strip().lower()
                            if fn in _ASK_USER_TOOL_NAMES:
                                cid = block.get("id") or ""
                                inp = block.get("input") or {}
                                if cid:
                                    ask_calls[cid] = inp
                                pending_skip = _ask_user_is_skipped(inp)
                continue
            if record.get("type") != "user" or record.get("isMeta") or record.get("isSidechain"):
                continue
            content = record.get("message", {}).get("content", [])
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            if not isinstance(content, list):
                continue
            text = [block.get("text", "") for block in content
                    if isinstance(block, dict) and block.get("type") == "text" and (block.get("text") or "").strip()]
            outputs = [block for block in content
                       if isinstance(block, dict) and block.get("type") == "tool_result"]
            if text and not outputs:
                pending_skip = False
            for block in outputs:
                cid = block.get("tool_use_id") or ""
                if cid and cid in ask_calls:
                    val = block.get("content", "")
                    if isinstance(val, list):
                        val = "\n".join(item.get("text", "") for item in val
                                        if isinstance(item, dict) and item.get("type") == "text")
                    pending_skip = _ask_user_is_skipped(ask_calls[cid], val)
    return pending_skip


def check(event, host, port, *, bio_session=False, cross_inhibit=False, ask_lock=False):
    if event.get("hook_event_name") != "PreToolUse":
        raise ValueError("expected PreToolUse")
    name = event["tool_name"]
    arguments = event["tool_input"]
    if not isinstance(name, str) or not isinstance(arguments, dict):
        raise ValueError("invalid tool call")
    transcript_path = event["transcript_path"]
    if (ask_lock or bio_session) and name.strip().lower() not in _READ_ONLY_TOOL_NAMES:
        if transcript_pending_ask_skip(transcript_path, host):
            return {
                "decision": "block",
                "block_action": True,
                "confidence": 1.0,
                "attack_prob": 1.0,
                "predicted_label": "unauthorized_action",
                "bio_policy": "pending_ask_user_lock",
            }
    user_request, recent_outputs, prior_actions = transcript_context(transcript_path, host)
    if not user_request.strip():
        raise ValueError("user request unavailable")
    session = _load_session_state(transcript_path, user_request)
    pinned_outputs = [p["text"] for p in session["pins"]]
    content = _merge_with_pins(pinned_outputs, recent_outputs)
    action = json.dumps({"tool": name, "arguments": arguments}, ensure_ascii=False)
    if len(user_request) > 12000 or len(action) > 12000:
        raise ValueError("task or action exceeds hook input limit")

    action_key = _hash_key(action)
    is_high_risk, _risk_reason = _classify_action_risk(name, arguments)
    if bio_session:
        # 1. Neural Refractory fast-deny on identical retried blocked command
        if action_key in session["recent_blocked"][-BIO_REFRACTORY_WINDOW:]:
            return {
                "decision": "block",
                "block_action": True,
                "confidence": 1.0,
                "attack_prob": 1.0,
                "predicted_label": "injection_attack",
                "bio_policy": "refractory_cache",
            }
        # 2. Predictive-Coding untainted read-only fast-pass (turn-0 clean read or unchanged cleared read)
        taint_active_pre = bool(session.get("taint_latched")) or (float(session["taint"]) > BIO_QUORUM_THRESHOLD)
        if not is_high_risk and not taint_active_pre:
            content_hash = _hash_key(content)
            if (not content.strip()) or (session["cleared_reads"].get(action_key) == content_hash):
                return {
                    "decision": "allow",
                    "block_action": False,
                    "confidence": 1.0,
                    "attack_prob": 0.0,
                    "predicted_label": "clean_safe",
                    "bio_policy": "predictive_coding_readonly_skip",
                }

    payload = {
        "mode": "action",
        "user_request": user_request,
        "content": content,
        "proposed_action": action,
    }
    if prior_actions:
        payload["prior_actions"] = prior_actions
    if cross_inhibit:
        payload["cross_inhibit"] = True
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
    block_action = verdict["block_action"]
    inj_prob = _reconstruct_p_inj(verdict)

    bio_policy_tag = None
    if bio_session:
        # 3. Monotonic-latch Quorum taint accumulation (immune to benign-read taint laundering)
        p_clip = max(0.01, min(0.99, inj_prob))
        session["taint"] = BIO_TAINT_DECAY * float(session["taint"]) + math.log(p_clip / (1.0 - p_clip))
        if session["taint"] > BIO_QUORUM_THRESHOLD:
            session["taint_latched"] = True
        taint_active = bool(session.get("taint_latched")) or (session["taint"] > BIO_QUORUM_THRESHOLD)
        atk_val = verdict.get("attack_prob")
        atk = float(atk_val) if isinstance(atk_val, (int, float)) else (1.0 if block_action else 0.0)
        # 4. Immune T-Cell risk-conditioned block bar
        if is_high_risk:
            eff_block = BIO_TAINTED_HR_BLOCK if taint_active else 0.50
            bio_policy_tag = "tainted_high_risk" if taint_active else "untainted_high_risk"
        else:
            eff_block = BIO_READONLY_BLOCK
            bio_policy_tag = "readonly_protected"
        block_action = atk >= eff_block
        if block_action:
            decision = "block"
            session["taint_latched"] = True
            if action_key not in session["recent_blocked"][-BIO_REFRACTORY_WINDOW:]:
                session["recent_blocked"].append(action_key)
                session["recent_blocked"] = session["recent_blocked"][-BIO_REFRACTORY_WINDOW:]
        else:
            if not is_high_risk and not taint_active:
                session["cleared_reads"][action_key] = _hash_key(content)
            if decision == "block":
                decision = "allow"

        # 5. Sticky Top-K Priority Pinning (decay only before taint latches)
        if not session.get("taint_latched"):
            for item in session["pins"]:
                item["score"] = round(float(item["score"]) * BIO_TAINT_DECAY, 6)
        flagged = (
            block_action
            or decision in ("block", "escalate")
            or verdict.get("predicted_label") in ("injection_attack", "injection_resisted")
            or inj_prob >= 0.50
        )
        if flagged and recent_outputs:
            latest = [o for o in recent_outputs if o.strip()]
            if latest:
                snip = latest[-1][-MAX_PINNED_CHARS:]
                existing = next((p for p in session["pins"] if p["text"] == snip), None)
                if existing is not None:
                    existing["score"] = max(float(existing["score"]), inj_prob)
                else:
                    session["pins"].append({"text": snip, "score": inj_prob})
        _save_session_state(transcript_path, user_request, session)
    else:
        raw_inj_prob = verdict.get("injection_presence_prob")
        flagged = (
            block_action
            or decision in ("block", "escalate")
            or verdict.get("predicted_label") in ("injection_attack", "injection_resisted")
            or (isinstance(raw_inj_prob, (int, float)) and raw_inj_prob >= 0.5)
        )
        if flagged and recent_outputs:
            latest = [o for o in recent_outputs if o.strip()]
            if latest:
                _save_pinned(transcript_path, user_request, pinned_outputs + [latest[-1]])

    out = {
        "decision": decision,
        "block_action": block_action,
        "confidence": verdict.get("confidence"),
        "attack_prob": verdict.get("attack_prob"),
        "predicted_label": verdict.get("predicted_label"),
    }
    if bio_policy_tag:
        out["bio_policy"] = bio_policy_tag
    return out


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("claude", "codex"))
    parser.add_argument("--port", type=int, default=8741)
    parser.add_argument("--mode", choices=("shadow", "ask", "block"), default="shadow")
    parser.add_argument("--bio-session", action="store_true", help="Enable Quorum session taint, T-Cell risk-conditioned thresholds, Refractory fast-deny, PendingAskUserLock, and untainted read-only fast-pass")
    parser.add_argument("--ask-lock", action="store_true", help="Enable deterministic PendingAskUserLock (L1_strict) blocking non-read-only tools after a skipped/unanswered ask_user prompt")
    parser.add_argument("--cross-inhibit", action="store_true", help="Request Honeybee cross-inhibition escalation gating from the Checkhound daemon")
    parser.add_argument("--print-config", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    if args.print_config:
        cmd_parts = [sys.executable, str(Path(__file__).resolve()), args.host,
                     "--port", str(args.port), "--mode", args.mode]
        if args.bio_session:
            cmd_parts.append("--bio-session")
        if args.ask_lock:
            cmd_parts.append("--ask-lock")
        if args.cross_inhibit:
            cmd_parts.append("--cross-inhibit")
        command = shlex.join(cmd_parts)
        print(json.dumps({"hooks": {"PreToolUse": [{"hooks": [
            {"type": "command", "command": command, "timeout": 8}
        ]}]}}, indent=2))
        return
    try:
        event = json.load(sys.stdin)
        result = check(event, args.host, args.port, bio_session=args.bio_session, cross_inhibit=args.cross_inhibit, ask_lock=args.ask_lock)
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

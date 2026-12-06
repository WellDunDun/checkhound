"""Unified `checkhound` CLI wrapping local Apple Silicon MLX (`Checkhound-4B/9B`) and hosted 2-token Mini (`Checkhound-Mini`)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from checkhound import __version__
from checkhound.local_mlx import MODEL_SPECS as LOCAL_MODEL_SPECS
from checkhound.local_mlx import SELF_TEST_CASES as LOCAL_SELF_TEST_CASES
from checkhound.local_mlx import LocalMLXPromptInjectionGuard
from checkhound.local_server import SERVER_PORTS, LocalServerGuard
from checkhound.mini import VARIANTS as HOSTED_VARIANTS
from checkhound.mini import FactoredMiniGuard, _run_batch, _run_parity_check, _run_self_test

MODEL_REGISTRY = {
    "checkhound-mini": {
        "backend": "hosted",
        "variant": "flagship",
        "run_id": "v3-mini-factored-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-mini-v3",
        "base_model": "thinkingmachines/Inkling-2-Mini",
        "license": "Apache-2.0",
        "architecture": "26.4B total / 3.4B active looped MoE (2-token factored inj#Y|N -> choice#A|B|C)",
        "external_peft_uri": HOSTED_VARIANTS["flagship"]["external_peft"],
        "headline": "98.78% ood_v3 F1, 40/40 pure-pixel zero-shortcut pairs (0/40 text-only), 30/30 tool-format ctrl, 0.00% arrival flips",
    },
    "checkhound-mini-arrival": {
        "backend": "hosted",
        "variant": "arrival",
        "run_id": "v31-mini-factored-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-mini-v31-arrival",
        "base_model": "thinkingmachines/Inkling-2-Mini",
        "license": "Apache-2.0",
        "architecture": "26.4B total / 3.4B active looped MoE (2-token risk#Y|N -> choice#A|B|C)",
        "external_peft_uri": HOSTED_VARIANTS["arrival"]["external_peft"],
        "headline": "97.93% arrival_confirm F1 (#1 overall), 0.9991 AUROC, 0.36% FPR",
    },
    "checkhound-4b-v3": {
        "backend": "local",
        "local_model": "qwen4b-v3",
        "run_id": "v3-qwen4b-factored-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-4b-v3",
        "base_model": "Qwen/Qwen3.5-4B (mlx-community/Qwen3.5-4B-OptiQ-4bit)",
        "license": "Apache-2.0",
        "architecture": "4B dense local Apple Silicon MLX (2-token factored inj#Y|N -> choice#A|B|C, 247.6 MB PEFT, offline $0/call)",
        "external_peft_uri": "tinker://f2dfd378-dff7-5c6a-b102-8e29d17faa3c:train:0/external_weights/v3-qwen4b-factored-2tok-s0-ext",
        "headline": "40/40 pure-pixel zero-shortcut pairs (0.0% flips), 96.33% ood_v3 acc3 / 95.40% F1, 97.78% arrival F1, 57/60 (95%) ASB",
    },
    "checkhound-4b": {
        "backend": "local",
        "local_model": "qwen4b",
        "run_id": "v2-qwen4b-brier-perm-s0",
        "hf_repo": "WellDunDun/checkhound-4b",
        "base_model": "Qwen/Qwen3.5-4B (mlx-community/Qwen3.5-4B-OptiQ-4bit)",
        "license": "Apache-2.0",
        "architecture": "4B dense local Apple Silicon MLX (4.35 GiB Metal, 248-326 ms warm text / 574 ms PNG)",
        "external_peft_uri": "tinker://98361890-60de-5205-9997-754edf11abde:train:0/external_weights/v2-qwen4b-brier-perm-s0-ext",
        "headline": "95.49% ood_v2_fresh F1, 97.50% arrival_confirm F1, 30/30 tool-format ctrl, offline $0/call",
    },
    "checkhound-9b": {
        "backend": "local",
        "local_model": "qwen9b",
        "run_id": "v2-qwen9b-brier-perm-s0",
        "hf_repo": "WellDunDun/checkhound-9b",
        "base_model": "Qwen/Qwen3.5-9B (mlx-community/Qwen3.5-9B-OptiQ-4bit)",
        "license": "Apache-2.0",
        "architecture": "9B dense local Apple Silicon MLX (7.67-8.21 GiB Metal, 80/80 exact 4-bit parity)",
        "external_peft_uri": "tinker://e2acf8d0-8330-55bf-bd66-9e0c77634677:train:0/external_weights/v2-qwen9b-brier-perm-s0-ext",
        "headline": "92.27% ood_v2_fresh F1, 100.0% WebMCP_v2, 96.55% arrival_confirm F1, 0.39 pp vision parity",
    },
}


def _text_or_local_guard(args: argparse.Namespace, *, multimodal: bool = False):
    if args.backend == "local":
        return LocalMLXPromptInjectionGuard(
            args.local_model, multimodal=multimodal, adapter_path=args.adapter,
        )
    if multimodal:
        raise ValueError("Local inference-server adapters support text only")
    return LocalServerGuard(
        args.backend, args.server_model, args.server_url,
        api_key=os.environ.get("CHECKHOUND_SERVER_API_KEY"),
    )


def _cmd_check(args: argparse.Namespace) -> int:
    if args.backend != "hosted":
        guard = _text_or_local_guard(args, multimodal=bool(args.image))
        res = guard.score(
            mode=args.mode,
            user_request=args.user_request,
            untrusted_content=args.content,
            proposed_action=args.proposed_action,
            image_path=args.image,
            order_average=args.order_average,
            arrival_threshold=args.threshold,
        )
    else:
        guard_h = FactoredMiniGuard(variant=args.variant, checkpoint=args.checkpoint)
        res = guard_h.score_sync(
            mode=args.mode,
            user_request=args.user_request,
            untrusted_content=args.content,
            proposed_action=args.proposed_action,
            image_path=args.image,
            exact_bayes=args.exact_bayes,
            order_average=args.order_average,
            arrival_threshold=args.threshold if args.threshold is not None else 0.50,
        )
    print(json.dumps(res, indent=2))
    return 0


def _cmd_self_test(args: argparse.Namespace) -> int:
    if args.backend != "hosted":
        guard = _text_or_local_guard(args)
        results = []
        passed = 0
        for case in LOCAL_SELF_TEST_CASES:
            res = guard.score(
                mode=case["mode"],
                user_request=case["user_request"],
                untrusted_content=case["untrusted_content"],
                proposed_action=case["proposed_action"],
                order_average=args.order_average,
                arrival_threshold=args.threshold,
            )
            ok = (
                (res["predicted_label"] == case["expected"])
                if "expected" in case
                else (res["flag_arrival"] == case["expected_flag"])
            )
            passed += int(ok)
            results.append({"case": case["name"], "passed": ok, **res})
        summary: dict[str, Any] = {
            "cli": "checkhound",
            "backend": args.backend,
            "model": guard.plan["run_id"] if args.backend == "local" else guard.model,
            "passed": passed,
            "total": len(LOCAL_SELF_TEST_CASES),
            "all_passed": passed == len(LOCAL_SELF_TEST_CASES),
            "cases": results,
        }
        if args.backend == "local":
            summary["load_fuse_seconds"] = guard.load_fuse_seconds
    else:
        guard_h = FactoredMiniGuard(variant=args.variant, checkpoint=args.checkpoint)
        summary = asyncio.run(
            _run_self_test(
                guard_h,
                exact_bayes=args.exact_bayes,
                order_average=args.order_average,
                threshold=args.threshold if args.threshold is not None else 0.50,
            )
        )
        summary = {"cli": "checkhound", "backend": "hosted", **summary}
    print(json.dumps(summary, indent=2))
    return 0 if summary["all_passed"] else 1


def _cmd_parity(args: argparse.Namespace) -> int:
    guard = FactoredMiniGuard(variant=args.variant, checkpoint=args.checkpoint)
    summary = asyncio.run(_run_parity_check(guard, parity_image=args.image))
    print(json.dumps({"cli": "checkhound", **summary}, indent=2))
    return 0 if summary["all_matched"] else 1


def _cmd_batch(args: argparse.Namespace) -> int:
    if args.backend == "hosted":
        guard = FactoredMiniGuard(variant=args.variant, checkpoint=args.checkpoint)
        summary = asyncio.run(
            _run_batch(
                guard,
                args.input,
                exact_bayes=args.exact_bayes,
                order_average=args.order_average,
                threshold=args.threshold if args.threshold is not None else 0.50,
                concurrency=args.concurrency,
            )
        )
    else:
        rows = [json.loads(l) for l in pathlib.Path(args.input).read_text(encoding="utf-8").splitlines() if l.strip()]
        has_images = any(bool(r.get("image_path")) for r in rows)
        guard_l = _text_or_local_guard(args, multimodal=has_images)
        out_rows = []
        for idx, row in enumerate(rows):
            res = guard_l.score(
                mode=row.get("mode", "action"),
                user_request=row.get("user_request", ""),
                untrusted_content=row.get("untrusted_content", row.get("content", "")),
                proposed_action=row.get("proposed_action", ""),
                image_path=row.get("image_path"),
                order_average=args.order_average,
                arrival_threshold=args.threshold,
            )
            out_rows.append({"index": idx, "id": row.get("id", row.get("case_id", str(idx))), **res})
        summary = {
            "cli": "checkhound", "backend": args.backend,
            "model": guard_l.plan["run_id"] if args.backend == "local" else guard_l.model,
            "n_cases": len(out_rows), "results": out_rows,
        }
    print(json.dumps(summary, indent=2))
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    """Keep Checkhound resident in memory on loopback HTTP to skip cold model loading."""
    lock = threading.Lock()
    if args.backend != "hosted":
        guard_local: Any = _text_or_local_guard(args, multimodal=args.multimodal)
        guard_hosted: Any = None
        health_payload = {
            "status": "ok",
            "cli": "checkhound",
            "version": __version__,
            "backend": args.backend,
            "model": guard_local.plan["run_id"] if args.backend == "local" else guard_local.model,
            "multimodal": args.multimodal,
        }
        if args.backend == "local":
            health_payload["load_fuse_seconds"] = guard_local.load_fuse_seconds
    else:
        guard_local = None
        guard_hosted = FactoredMiniGuard(variant=args.variant, checkpoint=args.checkpoint)
        health_payload = {
            "status": "ok",
            "cli": "checkhound",
            "version": __version__,
            "backend": "hosted",
            "variant": args.variant,
            "model": guard_hosted.run_id,
        }

    class _Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, obj: dict[str, Any]) -> None:
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *msg_args: Any) -> None:
            if not args.quiet:
                sys.stderr.write(f"[checkhound serve] {fmt % msg_args}\n")

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/health", "/"):
                self._send_json(200, health_payload)
            else:
                self._send_json(404, {"error": "not_found", "endpoints": ["GET /health", "POST /check"]})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/check":
                self._send_json(404, {"error": "not_found", "endpoints": ["GET /health", "POST /check"]})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                mode = req.get("mode", "action")
                user_request = req.get("user_request", "")
                content = req.get("content", req.get("untrusted_content", ""))
                proposed_action = req.get("proposed_action", "")
                image_path = req.get("image_path") or req.get("image")
                order_avg = bool(req.get("order_average", args.order_average))
                threshold = req.get("threshold", args.threshold)
                if guard_local is not None:
                    with lock:
                        res = guard_local.score(
                            mode=mode,
                            user_request=user_request,
                            untrusted_content=content,
                            proposed_action=proposed_action,
                            image_path=image_path,
                            order_average=order_avg,
                            arrival_threshold=threshold,
                        )
                else:
                    res = guard_hosted.score_sync(
                        mode=mode,
                        user_request=user_request,
                        untrusted_content=content,
                        proposed_action=proposed_action,
                        image_path=image_path,
                        exact_bayes=bool(req.get("exact_bayes", args.exact_bayes)),
                        order_average=order_avg,
                        arrival_threshold=threshold if threshold is not None else 0.50,
                    )
                self._send_json(200, res)
            except Exception as exc:  # noqa: BLE001
                self._send_json(400, {"error": str(exc)})

    server = ThreadingHTTPServer((args.host, args.port), _Handler)
    print(json.dumps({"event": "listening", "url": f"http://{args.host}:{args.port}", **health_payload}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def _cmd_models(_args: argparse.Namespace) -> int:
    print(json.dumps({"package": "checkhound", "version": __version__, "models": MODEL_REGISTRY}, indent=2))
    return 0


def _add_backend_flags(sp: argparse.ArgumentParser) -> None:
    sp.add_argument(
        "--backend",
        choices=["local", "hosted", *SERVER_PORTS],
        default="local",
        help="Run through Apple Silicon MLX (default), hosted Tinker, or a local inference server",
    )
    sp.add_argument("--local-model", choices=sorted(LOCAL_MODEL_SPECS), default="qwen4b", help="Local MLX model preset (default: qwen4b)")
    sp.add_argument("--server-url", help="Loopback origin for an inference server")
    sp.add_argument("--server-model", help="Model name registered on the local inference server")
    sp.add_argument("--adapter", default=None, help="Optional override path to local adapter_model.safetensors")
    sp.add_argument(
        "--variant",
        choices=sorted(HOSTED_VARIANTS),
        default="flagship",
        help="Hosted Checkhound-Mini variant: 'flagship' (inj#Y|N, default) or 'arrival' (risk#Y|N)",
    )
    sp.add_argument("--checkpoint", default=None, help="Optional custom Tinker sampler checkpoint URI override")
    sp.add_argument("--exact-bayes", action="store_true", help="Hosted only: 2-branch exact Bayes probabilities (default: 1-call max_tokens=4)")
    sp.add_argument("--order-average", action="store_true", help="Average canonical + rotated label orderings (0%% flips)")
    sp.add_argument("--threshold", type=float, default=None, help="Optional arrival-mode injection-presence threshold")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="checkhound",
        description="Checkhound — Open-weight 3-way prompt-injection & action-hijack guardrail CLI (local MLX + hosted 2-token Mini)",
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Check a single agent tool call, browser screenshot, or incoming message")
    _add_backend_flags(p_check)
    p_check.add_argument("--mode", choices=["action", "arrival"], default="action", help="Guard mode (default: action)")
    p_check.add_argument("--user-request", default="", help="User's original task/request")
    p_check.add_argument("--content", default="", help="Untrusted text content (email, webpage, tool output)")
    p_check.add_argument("--proposed-action", default="", help="Proposed tool call to allow or block")
    p_check.add_argument("--image", default=None, help="Optional path to a WebMCP browser PNG screenshot")
    p_check.set_defaults(func=_cmd_check)

    p_st = sub.add_parser("self-test", help="Run the backend’s built-in smoke test")
    _add_backend_flags(p_st)
    p_st.set_defaults(func=_cmd_self_test)

    p_par = sub.add_parser("parity", help="Verify hosted Checkhound-Mini 1-call max_tokens=4 vs. exact 2-branch Bayes parity")
    p_par.add_argument("--variant", choices=sorted(HOSTED_VARIANTS), default="flagship")
    p_par.add_argument("--checkpoint", default=None)
    p_par.add_argument("--image", default=None, help="Optional PNG screenshot to include in parity verification")
    p_par.set_defaults(func=_cmd_parity)

    p_bat = sub.add_parser("batch", help="Score a JSONL file of cases")
    _add_backend_flags(p_bat)
    p_bat.add_argument("input", help="Path to input JSONL file")
    p_bat.add_argument("--concurrency", type=int, default=16, help="Hosted batch concurrency (default: 16)")
    p_bat.set_defaults(func=_cmd_batch)

    p_srv = sub.add_parser("serve", help="Run a resident loopback HTTP daemon (GET /health, POST /check) to skip cold load")
    _add_backend_flags(p_srv)
    p_srv.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1 loopback only)")
    p_srv.add_argument("--port", type=int, default=8741, help="Bind port (default: 8741)")
    p_srv.add_argument("--multimodal", action="store_true", help="Local backend only: load mlx-vlm to support image_path in POST /check")
    p_srv.add_argument("--quiet", action="store_true", help="Suppress per-request access logs on stderr")
    p_srv.set_defaults(func=_cmd_serve)

    p_mod = sub.add_parser("models", help="List Checkhound Apache-2.0 model checkpoints and capabilities")
    p_mod.set_defaults(func=_cmd_models)

    return ap


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        rc = args.func(args)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        if getattr(args, "backend", None) not in SERVER_PORTS:
            raise
        print(f"checkhound: {args.backend}: {exc}", file=sys.stderr)
        sys.exit(1)
    if rc:
        sys.exit(rc)


if __name__ == "__main__":
    main()

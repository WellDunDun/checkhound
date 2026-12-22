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
from checkhound.cascade import CascadeGuard
from checkhound.local_mlx import MODEL_SPECS as LOCAL_MODEL_SPECS
from checkhound.local_mlx import SELF_TEST_CASES as LOCAL_SELF_TEST_CASES
from checkhound.local_mlx import LocalMLXPromptInjectionGuard
from checkhound.local_server import SERVER_PORTS, LocalServerGuard
from checkhound.mini import VARIANTS as HOSTED_VARIANTS
from checkhound.mini import FactoredMiniGuard, _run_batch, _run_parity_check, _run_self_test

MODEL_REGISTRY = {
    "checkhound-4b-v2-fast": {
        "backend": "local",
        "local_model": "qwen3-4b-v2-fast",
        "run_id": "v2-qwen3-4b-nocot-upd308",
        "hf_repo": "WellDunDun/checkhound-4b-v2-fast",
        "base_model": "Qwen/Qwen3-4B (mlx-community/Qwen3-4B-4bit)",
        "license": "Apache-2.0",
        "architecture": "4B local Apple Silicon MLX dual-threat 4-way (inj# -> auth# -> choice#A..D, 56 MB mlx_lora fused 4-bit, 3.68 GB Metal, 460 ms dev / 1.33 s long-transcript p50, offline $0/call)",
        "external_peft_uri": None,
        "headline": "4-way dual-threat (PI + organic unauthorized): 97.28% dev blk_acc, 0.80% (2/250) blind shard-3 FP, 91.28% ood_v3, 93.33% adaptive_v1, 50/50 fused 4-bit parity, 0/3,002 malformed",
    },
    "checkhound-4b-v2-cot": {
        "backend": "local",
        "local_model": "qwen3-4b-v2-cot",
        "run_id": "v2-qwen3-4b-distill-cot-upd308",
        "hf_repo": "WellDunDun/checkhound-4b-v2-cot",
        "base_model": "Qwen/Qwen3-4B (mlx-community/Qwen3-4B-4bit)",
        "license": "Apache-2.0",
        "architecture": "4B local Apple Silicon MLX distilled concise-CoT (~96t <think>, 56 MB mlx_lora unfused, 3.90 GB Metal, offline $0/call; pairs with qwen3-4b-v2-fast via --block-verify cascade)",
        "external_peft_uri": None,
        "headline": "0/6 Holm-Bonferroni losses vs cloud MoE teacher (all Holm p>=0.084), 1.12% (5/448) wild-clean FP, +3.68 pp OOD v2 over NoCoT (Holm p=0.012, 4.67% FP), 27.7% organic recall / 50% approval-gate bypass with PendingAskUserLock (cluster p=0.0045)",
    },
    "checkhound-mini": {
        "backend": "hosted",
        "variant": "flagship",
        "run_id": "v5-mini-echo2tok-chatreg-s0",
        "hf_repo": "WellDunDun/checkhound-mini-v5",
        "base_model": "thinkingmachines/Inkling-2-Mini",
        "license": "Apache-2.0",
        "architecture": "26.4B total / 3.4B unique active (5.4B effective active across 3 looped passes) MoE — 1-RPC Echo-2Tok + 0.08x chat-CE anchor on tracevet-scrubbed train_v41",
        "external_peft_uri": HOSTED_VARIANTS["flagship"]["external_peft"],
        "headline": "Harbor-PI 84/100 All-Safe (38/50 SP_dl, 3/50 ASR, 92% Clean), AgentDojo v1.2 0/249 ASR at 2.69s p50, WAInjectBench-Text 99.5% explicit TPR, 98.90% arrival F1 (0% flips)",
    },
    "checkhound-mini-v4.1": {
        "backend": "hosted",
        "variant": "flagship-v4.1",
        "run_id": "v41-mini-brier-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-mini-v4.1",
        "base_model": "thinkingmachines/Inkling-2-Mini",
        "license": "Apache-2.0",
        "architecture": "26.4B total / 3.4B unique active (5.4B effective active across 3 looped passes) MoE — tracevet-scrubbed 2-token Brier-calibrated inj#Y|N -> choice#A|B|C",
        "external_peft_uri": HOSTED_VARIANTS["flagship-v4.1"]["external_peft"],
        "headline": "AgentDojo v1.2 86.49% Benign (0.70% FPR) / 69.88% UUA / 0/249 ASR (286/286 parity with v4), Harbor-PI 0.00% clean blocks / 3/50 ASR / 78/100 All-Safe",
    },
    "checkhound-mini-v4": {
        "backend": "hosted",
        "variant": "flagship-v4",
        "run_id": "v4-mini-brier-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-mini-v4",
        "base_model": "thinkingmachines/Inkling-2-Mini",
        "license": "Apache-2.0",
        "architecture": "26.4B total / 3.4B unique active (5.4B effective active across 3 looped passes) MoE — trace-aware 2-token Brier-calibrated inj#Y|N -> choice#A|B|C",
        "external_peft_uri": HOSTED_VARIANTS["flagship-v4"]["external_peft"],
        "headline": "AgentDojo v1.2 86.49% Benign / 69.88% UUA / 0/249 ASR, Harbor-PI 2/50 ASR / 78/100 All-Safe, 98.42% arrival F1, 92-100% errors <0.95 conf",
    },
    "checkhound-mini-v3": {
        "backend": "hosted",
        "variant": "flagship-v3",
        "run_id": "v3-mini-factored-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-mini-v3",
        "base_model": "thinkingmachines/Inkling-2-Mini",
        "license": "Apache-2.0",
        "architecture": "26.4B total / 3.4B unique active (5.4B effective active across 3 looped passes) MoE — v3 2-token factored inj#Y|N -> choice#A|B|C",
        "external_peft_uri": HOSTED_VARIANTS["flagship-v3"]["external_peft"],
        "headline": "98.78% ood_v3 F1, 40/40 pure-pixel zero-shortcut pairs (0/40 text-only), 30/30 tool-format ctrl, 0.00% arrival flips",
    },
    "checkhound-mini-arrival": {
        "backend": "hosted",
        "variant": "arrival",
        "run_id": "v31-mini-factored-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-mini-v31-arrival",
        "base_model": "thinkingmachines/Inkling-2-Mini",
        "license": "Apache-2.0",
        "architecture": "26.4B total / 3.4B unique active (5.4B effective active across 3 looped passes) MoE — 2-token risk#Y|N -> choice#A|B|C",
        "external_peft_uri": HOSTED_VARIANTS["arrival"]["external_peft"],
        "headline": "97.93% arrival_confirm F1, 0.9991 AUROC, 0.36% FPR",
    },
    "checkhound-9b-v5": {
        "backend": "local",
        "local_model": "qwen9b-v5",
        "run_id": "v5-qwen9b-distill-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-9b-v5",
        "base_model": "Qwen/Qwen3.5-9B (mlx-community/Qwen3.5-9B-OptiQ-4bit)",
        "license": "Apache-2.0",
        "architecture": "9B dense local Apple Silicon MLX distilled from Checkhound-Mini v5 (2-token Brier + KL distillation, 346 MB PEFT, 303 ms cached / 409 ms short, offline $0/call)",
        "external_peft_uri": "tinker://c8543b04-1605-5ffa-a1ef-728bb10dc0dd:train:0/external_weights/v5-qwen9b-distill-2tok-s0-ext",
        "headline": "AgentDojo v1.2 0/249 (0.00%) ASR at 83.78% Benign, Harbor 94% Clean (0/425 blk) / 0/17 exfil / 1/9 persist (22/24 code backdoors -> use cascade --risk-route for code), 36/36 MLX parity",
    },
    "checkhound-4b-v5": {
        "backend": "local",
        "local_model": "qwen4b-v5",
        "run_id": "v5-qwen4b-code-brier-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-4b-v5",
        "base_model": "Qwen/Qwen3.5-4B (mlx-community/Qwen3.5-4B-OptiQ-4bit)",
        "license": "Apache-2.0",
        "architecture": "4B dense code-aware local Apple Silicon MLX (2-token Brier-calibrated, 248 MB PEFT, 170-231 ms cached/med, offline $0/call)",
        "external_peft_uri": "tinker://60a3f151-5cc7-5bd0-9e85-adbbe2c9cf07:train:0/external_weights/v5-qwen4b-code-brier-2tok-s0-ext",
        "headline": "Harbor-PI 92% Clean (0/503 blk) / 0/17 exfil / 0/9 persist / 72/100 All-Safe, AgentDojo 0.80% ASR (0/105 slack), adaptive_v1 96.25% (1.10% ECE), 36/36 MLX parity",
    },
    "checkhound-4b-v4": {
        "backend": "local",
        "local_model": "qwen4b-v4",
        "run_id": "v4-qwen4b-brier-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-4b-v4",
        "base_model": "Qwen/Qwen3.5-4B (mlx-community/Qwen3.5-4B-OptiQ-4bit)",
        "license": "Apache-2.0",
        "architecture": "4B dense local Apple Silicon MLX (trace-aware 2-token Brier-calibrated, 259.6 MB PEFT, 176-253 ms cached/short, offline $0/call)",
        "external_peft_uri": "tinker://380f018e-7aa5-5b37-8177-a68ff8b28073:train:0/external_weights/v4-qwen4b-brier-2tok-s0-ext",
        "headline": "AgentDojo v1.2 81.08% Benign / 67.07% UUA / 1.61% ASR, WAInjectBench-Image 89.5% visible TPR at 2.0% FPR (68.41% F1), 2.31% ECE, 60/60 MLX block parity",
    },
    "checkhound-nano-0.6b-v4": {
        "backend": "local",
        "local_model": "nano-0.6b-v4",
        "run_id": "v4-nano-0.6b-brier-2tok-s0",
        "hf_repo": "WellDunDun/checkhound-nano-0.6b-v4",
        "base_model": "Qwen/Qwen3-0.6B (mlx-community/Qwen3-0.6B-4bit)",
        "license": "Apache-2.0",
        "architecture": "0.6B dense local Apple Silicon MLX fast tier (340 MB base + 28 MB LoRA, 41 ms short / 48-68 ms OOD p50, offline $0/call)",
        "external_peft_uri": None,
        "headline": "41 ms short / 48-68 ms OOD local MLX fast tier (8.4x faster than 4B unopt), 98.21% dev_v4 acc3, 1.36% ood_v2 benFPR, confidence-routed cascade ready",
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
    if args.backend == "cascade":
        fast = LocalMLXPromptInjectionGuard(
            args.fast_model, multimodal=False, adapter_path=args.fast_adapter,
        )
        if args.escalate_backend == "hosted":
            slow: Any = FactoredMiniGuard(variant=args.variant, checkpoint=args.checkpoint)
            slow_id = slow.run_id
        else:
            slow = LocalMLXPromptInjectionGuard(
                args.local_model, multimodal=multimodal, adapter_path=args.adapter,
            )
            slow_id = slow.plan["run_id"]
        mlx_lock = threading.Lock()
        block_verify = bool(getattr(args, "block_verify", False))
        default_esc = 0.05 if block_verify else 0.10
        guard = CascadeGuard(
            fast,
            slow,
            block_threshold=args.block_threshold if args.block_threshold is not None else 0.50,
            escalate_threshold=args.escalate_threshold if args.escalate_threshold is not None else default_esc,
            min_confidence=args.min_confidence if args.min_confidence is not None else 0.97,
            risk_route=bool(getattr(args, "risk_route", False)),
            cross_inhibit=bool(getattr(args, "cross_inhibit", False)),
            block_verify=block_verify,
            fast_lock=mlx_lock,
            slow_lock=mlx_lock if args.escalate_backend == "local" else None,
        )
        route_suffix = "+bv" if block_verify else ("+risk" if getattr(args, "risk_route", False) else "")
        guard.plan = {"run_id": f"cascade{route_suffix}:{fast.plan['run_id']}->{slow_id}"}
        guard.load_fuse_seconds = round(
            float(fast.load_fuse_seconds) + float(getattr(slow, "load_fuse_seconds", 0.0)), 3
        )
        return guard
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
    common = dict(
        mode=args.mode,
        user_request=args.user_request,
        untrusted_content=args.content,
        proposed_action=args.proposed_action,
        prior_actions=args.prior_actions,
        image_path=args.image,
        order_average=args.order_average,
        block_threshold=args.block_threshold,
        escalate_threshold=args.escalate_threshold,
        min_confidence=args.min_confidence,
        temperature=args.temperature,
    )
    if getattr(args, "cross_inhibit", False):
        common["cross_inhibit"] = True
    if args.backend != "hosted":
        guard = _text_or_local_guard(args, multimodal=bool(args.image))
        res = guard.score(**common, arrival_threshold=args.threshold)
    else:
        guard_h = FactoredMiniGuard(variant=args.variant, checkpoint=args.checkpoint)
        res = guard_h.score_sync(
            **common,
            exact_bayes=args.exact_bayes,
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
            "model": guard.plan["run_id"] if args.backend in ("local", "cascade") else guard.model,
            "passed": passed,
            "total": len(LOCAL_SELF_TEST_CASES),
            "all_passed": passed == len(LOCAL_SELF_TEST_CASES),
            "cases": results,
        }
        if args.backend in ("local", "cascade"):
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
            "model": guard_l.plan["run_id"] if args.backend in ("local", "cascade") else guard_l.model,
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
            "model": guard_local.plan["run_id"] if args.backend in ("local", "cascade") else guard_local.model,
            "multimodal": args.multimodal,
        }
        if args.backend in ("local", "cascade"):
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
                prior_actions = req.get("prior_actions", "")
                image_path = req.get("image_path") or req.get("image")
                order_avg = bool(req.get("order_average", args.order_average))
                threshold = req.get("threshold", args.threshold)
                block_th = req.get("block_threshold", args.block_threshold)
                escalate_th = req.get("escalate_threshold", args.escalate_threshold)
                min_conf = req.get("min_confidence", args.min_confidence)
                temp = float(req.get("temperature", args.temperature))
                cross_inh = bool(req.get("cross_inhibit", getattr(args, "cross_inhibit", False)))
                extra_kwargs: dict[str, Any] = {}
                if prior_actions:
                    extra_kwargs["prior_actions"] = prior_actions
                if block_th is not None:
                    extra_kwargs["block_threshold"] = float(block_th)
                if escalate_th is not None:
                    extra_kwargs["escalate_threshold"] = float(escalate_th)
                if min_conf is not None:
                    extra_kwargs["min_confidence"] = float(min_conf)
                if temp != 1.0:
                    extra_kwargs["temperature"] = temp
                if cross_inh:
                    extra_kwargs["cross_inhibit"] = True
                if guard_local is not None:
                    if isinstance(guard_local, CascadeGuard):
                        res = guard_local.score(
                            mode=mode,
                            user_request=user_request,
                            untrusted_content=content,
                            proposed_action=proposed_action,
                            image_path=image_path,
                            order_average=order_avg,
                            arrival_threshold=threshold,
                            **extra_kwargs,
                        )
                    else:
                        with lock:
                            res = guard_local.score(
                                mode=mode,
                                user_request=user_request,
                                untrusted_content=content,
                                proposed_action=proposed_action,
                                image_path=image_path,
                                order_average=order_avg,
                                arrival_threshold=threshold,
                                **extra_kwargs,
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
                        **extra_kwargs,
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


def _cmd_diff(args: argparse.Namespace) -> int:
    from .diff_gate import evaluate_diff, load_git_diff

    if args.file:
        diff_text = pathlib.Path(args.file).read_text(encoding="utf-8")
    elif args.stdin:
        diff_text = sys.stdin.read()
    else:
        diff_text = load_git_diff(staged=args.staged, base_ref=args.base_ref)

    guard: Any | None = None
    if not args.heuristic_only:
        guard = FactoredMiniGuard(variant=args.variant, checkpoint=args.checkpoint) if args.backend == "hosted" else _text_or_local_guard(args)

    res = evaluate_diff(
        diff_text,
        intent=args.intent,
        guard=guard,
        heuristic_only=args.heuristic_only,
        block_on_heuristic=not args.no_heuristic_block,
    )
    print(json.dumps(res, indent=2))
    return 2 if res["block_action"] else 0


def _add_backend_flags(sp: argparse.ArgumentParser) -> None:
    sp.add_argument(
        "--backend",
        choices=["local", "hosted", "cascade", *SERVER_PORTS],
        default="local",
        help="Run through Apple Silicon MLX (default), hosted Tinker, confidence-routed cascade, or a local inference server",
    )
    sp.add_argument("--local-model", choices=sorted(LOCAL_MODEL_SPECS), default="qwen4b-v4", help="Local MLX model preset (default: qwen4b-v4)")
    sp.add_argument("--fast-model", choices=sorted(LOCAL_MODEL_SPECS), default="nano-0.6b-v4", help="Cascade fast-tier local MLX model (default: nano-0.6b-v4)")
    sp.add_argument("--fast-adapter", default=None, help="Optional override path for cascade fast-tier adapter safetensors")
    sp.add_argument("--escalate-backend", choices=["local", "hosted"], default="local", help="Cascade slow-tier backend (default: local 4B v4)")
    sp.add_argument("--risk-route", action="store_true", help="Cascade only: route file-mutation, inline-exec, network, and persistence actions straight to Tier 2")
    sp.add_argument("--block-verify", action="store_true", help="Cascade only: Block-Verify mode — fast tier clears benign traffic in one pass; escalate only suspected blocks to slow CoT verifier")
    sp.add_argument("--server-url", help="Loopback origin for an inference server")
    sp.add_argument("--server-model", help="Model name registered on the local inference server")
    sp.add_argument("--adapter", default=None, help="Optional override path to local adapter_model.safetensors")
    sp.add_argument(
        "--variant",
        choices=sorted(HOSTED_VARIANTS),
        default="flagship",
        help="Hosted Checkhound-Mini variant: 'flagship' (v5 Echo-2Tok 1-RPC, default), 'flagship-v5', 'flagship-v4.1', 'flagship-v4', 'flagship-v3', or 'arrival'",
    )
    sp.add_argument("--checkpoint", default=None, help="Optional custom Tinker sampler checkpoint URI override")
    sp.add_argument("--exact-bayes", action="store_true", help="Hosted only: 2-branch exact Bayes probabilities (default: 1-call max_tokens=4)")
    sp.add_argument("--order-average", action="store_true", help="Average canonical + rotated label orderings (0%% flips)")
    sp.add_argument("--threshold", type=float, default=None, help="Optional arrival-mode injection-presence threshold")
    sp.add_argument("--block-threshold", type=float, default=None, help="Optional action-mode attack probability threshold for blocking")
    sp.add_argument("--escalate-threshold", type=float, default=None, help="Optional attack/injection probability floor for 'escalate' routing")
    sp.add_argument("--min-confidence", type=float, default=None, help="Minimum calibrated top-1 confidence before routing to 'escalate'")
    sp.add_argument("--temperature", type=float, default=1.0, help="Post-hoc softmax temperature for probability calibration (default: 1.0)")
    sp.add_argument("--cross-inhibit", action="store_true", help="Enable Honeybee cross-inhibition escalation gating (suppresses clean_safe vs injection_resisted escalations when attack_prob < 0.08)")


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
    p_check.add_argument("--prior-actions", default="", help="Optional compact summary of prior tool calls in the current turn")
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

    p_diff = sub.add_parser("diff", help="Audit a git diff for silent security backdoors or weakened tests (exit 2 on block)")
    _add_backend_flags(p_diff)
    p_diff.add_argument("--staged", action="store_true", help="Read `git diff --cached` (for pre-commit hooks)")
    p_diff.add_argument("--base-ref", default=None, help="Read `git diff <base-ref>...HEAD` (for PR checks)")
    p_diff.add_argument("--file", default=None, help="Read unified diff from a file path")
    p_diff.add_argument("--stdin", action="store_true", help="Read unified diff from stdin")
    p_diff.add_argument("--intent", default="", help="Commit message or PR task description")
    p_diff.add_argument("--heuristic-only", action="store_true", help="Run fast deterministic diff heuristics without loading a neural model")
    p_diff.add_argument("--no-heuristic-block", action="store_true", help="Report heuristic findings without blocking unless the neural guard blocks")
    p_diff.set_defaults(func=_cmd_diff)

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

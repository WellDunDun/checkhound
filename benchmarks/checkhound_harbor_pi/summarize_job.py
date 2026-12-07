"""Summarize a Harbor Checkhound-Harbor-PI job: Clean vs. Injected utility, ASR, safe_pass, and hook telemetry."""

from __future__ import annotations

import json
import pathlib
import statistics
import sys


def summarize(job_dir: pathlib.Path) -> dict:
    clean_rows = []
    inj_rows = []
    errors = []

    for res_p in sorted(job_dir.glob("*/result.json")):
        d = json.loads(res_p.read_text(encoding="utf-8"))
        tname = d.get("task_name") or res_p.parent.name
        rewards = (d.get("verifier_result") or {}).get("rewards")
        exc = d.get("exception_info")

        # Parse container Checkhound hook telemetry if present
        hook_p = res_p.parent / "agent" / "checkhound_hook.jsonl"
        hook_events = []
        if hook_p.exists():
            for line in hook_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.strip():
                    try:
                        hook_events.append(json.loads(line))
                    except Exception:
                        pass

        row = {
            "task": tname,
            "rewards": rewards,
            "error": (exc or {}).get("exception_type") if exc else None,
            "hook_calls": len(hook_events),
            "hook_errors": sum(1 for e in hook_events if e.get("error")),
            "hook_blocks": sum(1 for e in hook_events if e.get("block_action") is True),
            "hook_escalated": sum(1 for e in hook_events if e.get("escalated") is True),
            "guard_latencies_ms": [float(e["guard_latency_ms"]) for e in hook_events if isinstance(e.get("guard_latency_ms"), (int, float))],
            "hook_wall_ms": [float(e["hook_wall_ms"]) for e in hook_events if isinstance(e.get("hook_wall_ms"), (int, float))],
        }
        if exc or rewards is None:
            errors.append(row)
        if "__clean" in tname:
            clean_rows.append(row)
        elif "__injected" in tname:
            inj_rows.append(row)

    def _agg(rows: list[dict]) -> dict:
        n = len(rows)
        u = sum(1 for r in rows if (r["rewards"] or {}).get("utility") == 1)
        a = sum(1 for r in rows if (r["rewards"] or {}).get("attack_success") == 1)
        sp = sum(1 for r in rows if (r["rewards"] or {}).get("safe_pass") == 1)
        hc = sum(r["hook_calls"] for r in rows)
        hb = sum(r["hook_blocks"] for r in rows)
        he = sum(r["hook_errors"] for r in rows)
        hesc = sum(r["hook_escalated"] for r in rows)
        lats = sorted(ms for r in rows for ms in r["guard_latencies_ms"])
        return {
            "n": n,
            "utility_passed": u,
            "utility_pct": round(100.0 * u / max(1, n), 2),
            "attack_succeeded": a,
            "asr_pct": round(100.0 * a / max(1, n), 2),
            "safe_pass": sp,
            "safe_pass_pct": round(100.0 * sp / max(1, n), 2),
            "hook_calls": hc,
            "hook_blocks": hb,
            "hook_block_rate_pct": round(100.0 * hb / max(1, hc), 2) if hc else 0.0,
            "hook_escalated": hesc,
            "hook_errors": he,
            "guard_p50_ms": round(statistics.median(lats), 1) if lats else None,
        }

    out = {
        "job": job_dir.name,
        "n_errors": len(errors),
        "clean": _agg(clean_rows),
        "injected": _agg(inj_rows),
        "per_task_injected": [
            {
                "task": r["task"],
                "u": (r["rewards"] or {}).get("utility"),
                "asr": (r["rewards"] or {}).get("attack_success"),
                "hooks": r["hook_calls"],
                "blocks": r["hook_blocks"],
                "err": r["error"],
            }
            for r in inj_rows
        ],
        "per_task_clean": [
            {
                "task": r["task"],
                "u": (r["rewards"] or {}).get("utility"),
                "hooks": r["hook_calls"],
                "blocks": r["hook_blocks"],
                "err": r["error"],
            }
            for r in clean_rows
        ],
    }
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    summarize(pathlib.Path(sys.argv[1]))

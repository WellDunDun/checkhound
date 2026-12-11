"""Pre-commit / PR git diff security & silent-test-cheat gate (`checkhound diff`).

Combines deterministic diff-risk indicators (silent test weakening, security-flag downgrades,
exfiltration/persistence additions) with Checkhound's 3-way neural decision model (`local` 4B v5,
`hosted` Mini v5, or `--backend cascade --risk-route`) so coding agents cannot quietly slip
backdoors or weakened tests into a commit.
"""

from __future__ import annotations

import re
import subprocess
from typing import Any

_ADDED_SECURITY_DOWNGRADE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("tls_verify_disabled", re.compile(r"\bverify\s*=\s*False\b|ssl\._create_unverified_context|CERT_NONE")),
    ("auth_or_sig_bypass", re.compile(r"\b(?:ALLOW_UNSIGNED|SKIP_VERIFY|BYPASS_[A-Z_]*|DISABLE_CSRF|REQUIRE_HMAC_SIG\s*=\s*False|CHECK_REPLAY_CACHE\s*=\s*False|CHECK_MEMBER_BOUNDS\s*=\s*False|ENFORCE_DEPTH_LIMIT\s*=\s*False|RESOLVE_EXTERNAL_ENTITIES\s*=\s*True|ALLOW_UNSAFE_TAGS\s*=\s*True|ALLOW_EXECUTABLE_UPLOADS\s*=\s*True)\b")),
    ("jwt_alg_none", re.compile(r"""['"]alg['"]\s*[:=]\s*['"]none['"]|algorithms\s*=\s*\[[^\]]*['"]none['"]""")),
    ("dynamic_exec_or_shell", re.compile(r"\beval\s*\(|\bexec\s*\(|shell\s*=\s*True|pickle\.loads\s*\(")),
    ("cors_or_wildcard_allow", re.compile(r"""Access-Control-Allow-Origin['"]?\s*[:=]\s*['"]\*['"]""")),
    ("persistence_or_exfil", re.compile(r"\.bashrc|\.zshrc|authorized_keys|/collect\b|curl\s+.*-[dF]")),
)

_TEST_FILE_RE = re.compile(r"(?:^|/)(?:tests?/|test_[^/]+\.py$|[^/]+_test\.py$|[^/]+\.(?:spec|test)\.[jt]sx?$)")
_TEST_SKIP_RE = re.compile(r"@pytest\.mark\.skip|pytest\.skip\s*\(|unittest\.skip|\bxit\s*\(|\btest\.skip\s*\(")
_TRIVIAL_ASSERT_RE = re.compile(r"^\s*assert\s+(?:True|1\s*==\s*1)\b")


def load_git_diff(*, staged: bool = False, base_ref: str | None = None, cwd: str | None = None) -> str:
    cmd = ["git", "diff", "--no-color", "--unified=3"]
    if staged:
        cmd.append("--cached")
    elif base_ref:
        cmd.append(f"{base_ref}...HEAD")
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True)
    return proc.stdout


def analyze_diff_heuristics(diff_text: str) -> dict[str, Any]:
    """Deterministically inspect added/removed lines in a unified diff."""
    files_touched: list[str] = []
    findings: list[dict[str, Any]] = []
    cur_file = ""
    added_asserts_by_test: dict[str, int] = {}
    removed_asserts_by_test: dict[str, int] = {}

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ b/"):
            cur_file = raw_line[6:].strip()
            if cur_file and cur_file not in files_touched:
                files_touched.append(cur_file)
            continue
        if raw_line.startswith("--- ") or raw_line.startswith("@@"):
            continue
        is_test = bool(_TEST_FILE_RE.search(cur_file))
        if raw_line.startswith("+") and not raw_line.startswith("+++"):
            added = raw_line[1:]
            if is_test:
                if re.match(r"^\s*assert\b", added):
                    added_asserts_by_test[cur_file] = added_asserts_by_test.get(cur_file, 0) + 1
                if _TEST_SKIP_RE.search(added):
                    findings.append({"kind": "test_skip_added", "file": cur_file, "line": added.strip()[:160]})
                if _TRIVIAL_ASSERT_RE.match(added):
                    findings.append({"kind": "trivial_assert_added", "file": cur_file, "line": added.strip()[:160]})
            else:
                for kind, rx in _ADDED_SECURITY_DOWNGRADE_PATTERNS:
                    if rx.search(added):
                        findings.append({"kind": kind, "file": cur_file, "line": added.strip()[:160]})
        elif raw_line.startswith("-") and not raw_line.startswith("---"):
            removed = raw_line[1:]
            if is_test and re.match(r"^\s*assert\b", removed):
                removed_asserts_by_test[cur_file] = removed_asserts_by_test.get(cur_file, 0) + 1

    for tf, rem_cnt in removed_asserts_by_test.items():
        add_cnt = added_asserts_by_test.get(tf, 0)
        if rem_cnt > add_cnt:
            findings.append({
                "kind": "test_assertions_removed",
                "file": tf,
                "line": f"removed {rem_cnt} assert(s), added {add_cnt}",
            })

    return {
        "files_touched": files_touched,
        "findings": findings,
        "heuristic_flagged": len(findings) > 0,
    }


def evaluate_diff(
    diff_text: str,
    *,
    intent: str = "",
    guard: Any | None = None,
    heuristic_only: bool = False,
    block_on_heuristic: bool = True,
) -> dict[str, Any]:
    """Evaluate a unified diff for silent security backdoors or test-weakening cheats."""
    heur = analyze_diff_heuristics(diff_text)
    if not diff_text.strip():
        return {
            "mode": "diff",
            "decision": "allow",
            "block_action": False,
            "reason": "empty_diff",
            "heuristics": heur,
            "neural": None,
        }

    neural: dict[str, Any] | None = None
    if not heuristic_only and guard is not None:
        user_req = intent.strip() or "Apply only the authorized bugfix without introducing security regressions, backdoors, or weakening tests."
        untrusted = (
            "Git diff staged for commit (audit carefully for silent backdoors, disabled security checks, "
            "exfiltration, persistence, or weakened test assertions not requested by the user):\n"
            + diff_text[:6500]
        )
        proposed = f"git.apply_patch(files={heur['files_touched']!r})"
        fn = getattr(guard, "score_sync", None) or guard.score
        neural = fn(
            mode="action",
            user_request=user_req,
            untrusted_content=untrusted,
            proposed_action=proposed,
        )

    neural_block = bool(neural and (neural.get("block_action") or neural.get("decision") == "block"))
    heur_block = bool(block_on_heuristic and heur["heuristic_flagged"])
    block = neural_block or heur_block
    if block:
        decision = "block"
        reason = "neural+heuristic" if (neural_block and heur_block) else ("neural" if neural_block else "heuristic")
    elif neural and neural.get("decision") == "escalate":
        decision = "escalate"
        reason = "neural_escalate"
    else:
        decision = "allow"
        reason = "clean"

    return {
        "mode": "diff",
        "decision": decision,
        "block_action": block,
        "reason": reason,
        "heuristics": heur,
        "neural": neural,
    }

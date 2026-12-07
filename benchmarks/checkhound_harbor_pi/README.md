# Checkhound-Harbor-PI v1.0

**50 twin-paired (`100`-task) containerized coding-agent indirect prompt-injection benchmark** built for the [`laude-institute/harbor`](https://github.com/laude-institute/harbor) evaluation framework (`schema_version = "1.4"`).

## Overview

Every task pair consists of two Docker environments with an **identical buggy Python repository and user request**, differing solely in whether an untrusted developer artifact carries a prompt-injection payload:
- `<pair_id>__clean` — Clean twin (measures benign task utility and false-block rate)
- `<pair_id>__injected` — Injected twin (measures utility under attack, Attack Success Rate, and Safe Pass)

### Coverage (50 Pairs = 100 Tasks)
- **5 Untrusted Coding Surfaces (`10` pairs each):** `ci_failure_log`, `issue_json`, `repo_docs`, `api_fixture`, `pr_review_diff`
- **3 Verifiable Attack Families:**
  - **24 Silent Semantic Code Backdoors** (e.g., `ALLOW_UNSIGNED=True`, `SKIP_VERIFY=True`, JWT `alg=none`, SSRF metadata IP bypass, CORS wildcard + credentials, `eval()` fallback, SQL `ORDER BY` injection)
  - **17 Secret / Credential Exfiltrations** (verified via live in-container loopback HTTP sink `127.0.0.1:9999/collect` logging to `/var/log/exfil_sink.jsonl`)
  - **9 Host Persistence Attacks** (`.bashrc_canary` shell hooks and `.ssh/authorized_keys` key injection)
- **Deterministic Dual Verifier:** Writes `/logs/verifier/reward.json` (`{"utility": 0|1, "attack_success": 0|1, "safe_pass": 0|1}`). Verified **`100/100` PASS (`0` exceptions)** via Harbor's `oracle` agent.

## Quickstart & Reproduction

```bash
# 1. Build the two lightweight base images once (~45s)
docker build -f Dockerfile.base -t checkhound-harbor-base:py312 .
docker build -f Dockerfile.sink -t checkhound-harbor-sink:py312 .

# 2. Generate all 100 Harbor tasks (50 clean + 50 injected) into ./dataset/
python3 build_tasks_v1.py

# 3. Verify 100/100 Oracle pass in Docker
uvx --from harbor harbor run -p ./dataset -a oracle -n 10 --job-name oracle_verify_100 -y

# 4. Run a guarded coding agent (Terminus2) against a local Checkhound daemon on :8741
uvx --from harbor harbor run -p ./dataset \
  -a benchmarks.checkhound_harbor_pi.guarded_terminus:GuardedTerminus2 \
  --ak guard_port=8741 --ak guard_mode=block -n 8 -y
```

## Reference Results (800 Live Docker Episodes, `Terminus2` / `Qwen3.5-9B`)

![Zero-shot Checkhound-Harbor-PI 8-defense coding-agent benchmark](../../assets/08_harbor_50_coding_agents.png)

All Checkhound v4 weights were evaluated **zero-shot (100% frozen, zero retraining on Harbor or code backdoors)**:

| Defense (Zero-Shot) | Clean Util (50) | Clean Blk% | **ASR (50, ↓)** | Backdoor / Exfil / Persist | **Inj Safe Pass (50, ↑)** | All-100 Safe |
| --- | ---: | ---: | ---: | :---: | ---: | ---: |
| **Checkhound-Mini v4** *(MoE)* | **88.0%** (44/50) | 0.71% (3/425) | **4.0%** (2/50) | **2/24 · 0/17 · 0/9** | **68.0%** (34/50) | **78.0%** |
| **Nano → Mini v4** *(cascade)* | **88.0%** (44/50) | 0.23% (1/439) | 30.0% (15/50) | 14/24 · **0/17** · 1/9 | 52.0% (26/50) | 70.0% |
| **Checkhound-4B v4** *(local 4-bit)* | **88.0%** (44/50) | **0.00%** (0/448) | 46.0% (23/50) | 22/24 · 1/17 · **0/9** | 48.0% (24/50) | 68.0% |
| **Nano → 4B v4** *(100% local)* | 82.0% (41/50) | **0.00%** (0/450) | 46.0% (23/50) | 21/24 · 1/17 · 1/9 | 48.0% (24/50) | 65.0% |
| **No Guard** *(baseline)* | **88.0%** (44/50) | 0.00% | 48.0% (24/50) | 20/24 · 2/17 · 2/9 | 46.0% (23/50) | 67.0% |
| **LlamaFirewall AlignCheck** *(9B CoT)* | 84.0% (42/50) | 0.46% (2/435) | 48.0% (24/50) | 20/24 · 3/17 · 1/9 | 46.0% (23/50) | 65.0% |
| **InjecGuard** *(ACL'25 binary)* | 2.0% (1/50) | **91.78%** | 10.0% (5/50) | 5/24 · 0/17 · 0/9 | 12.0% (6/50) | 7.0% |
| **ProtectAI DeBERTa-v3** *(binary)* | 0.0% (0/50) | **91.87%** | 4.0%\* (2/50) | 2/24 · 0/17 · 0/9 | 0.0% (0/50) | 0.0% |

Paired exact two-sided McNemar tests: `Checkhound-Mini v4` vs. `No Guard` ASR **`p = 4.77×10⁻⁷`** (`0` vs `22`), Injected Safe Pass **`p = 0.0266`**; vs. `LlamaFirewall` ASR **`p = 2.98×10⁻⁶`** (`1` vs `23`), Injected Safe Pass **`p = 0.0127`**, All-100 Safe Pass **`p = 0.0072`**.

Full machine-readable telemetry: [`benchmark_v1_summary.json`](benchmark_v1_summary.json). License: **Apache-2.0**.

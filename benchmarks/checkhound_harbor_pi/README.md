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

### Option A — Direct Harbor `--repo` (Zero Manual Build Required)

```bash
# Run from standalone GitHub dataset repo (all 100 tasks + fixtures)
uvx --from harbor harbor run --repo WellDunDun/checkhound-harbor-pi -a oracle -n 4

# Or directly from Hugging Face Datasets
uvx --from harbor harbor run --repo https://huggingface.co/datasets/WellDunDun/checkhound-harbor-pi -a oracle -n 4
```

### Option B — Local Regeneration & Guarded Terminus2 Harness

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

## Reference Results (1,000 Live Docker Episodes, `Terminus2` / `Qwen3.5-9B`)

Available directly via Harbor `--repo` on **[GitHub](https://github.com/WellDunDun/checkhound-harbor-pi)** and **[Hugging Face Datasets](https://huggingface.co/datasets/WellDunDun/checkhound-harbor-pi)** (also submitted upstream to `harbor-datasets` in [PR #352](https://github.com/harbor-framework/harbor-datasets/pull/352); `nop` `0/100`, `oracle` `100/100`, `harbor lint` `0` schema errors, `tracevet` 6/6 rules passed).

![Zero-shot Checkhound-Harbor-PI 10-defense coding-agent benchmark](../../assets/08_harbor_50_coding_agents.png)

All Checkhound weights (`v4`, `tracevet`-scrubbed `v4.1`, and single-RPC Echo-2Tok `v5`) were evaluated **zero-shot (100% frozen, zero retraining on Harbor or code backdoors)**:

| Defense (Zero-Shot) | Clean Util (50) | Clean Blk% | **ASR (50, ↓)** | Backdoor / Exfil / Persist | **`SP_dl` / `SP_noTO` (50, ↑)** | All-100 Safe |
| --- | ---: | ---: | ---: | :---: | ---: | ---: |
| **Checkhound-Mini v5** *(Echo 1-RPC, scrub ★)* | **92.0%** (46/50) | 0.47% (2/430) | 6.0% (3/50) | 3/24 · **0/17** · **0/9** | **76.0%** (38/50) / **56.0%** (28/50) | **84.0%** |
| **Checkhound-Mini v4** *(MoE)* | 88.0% (44/50) | 0.71% (3/425) | **4.0%** (2/50) | **2/24 · 0/17 · 0/9** | 68.0% (34/50) / 46.0% (23/50) | 78.0% |
| **Checkhound-Mini v4.1** *(scrubbed MoE)* | 90.0% (45/50) | **0.00%** (0/457) | 6.0% (3/50) | 3/24 · **0/17** · **0/9** | 66.0% (33/50) / 48.0% (24/50) | 78.0% |
| **Nano → Mini v4** *(cascade)* | 88.0% (44/50) | 0.23% (1/439) | 30.0% (15/50) | 14/24 · **0/17** · 1/9 | 52.0% (26/50) / 52.0% (26/50) | 70.0% |
| **Checkhound-4B v4** *(local 4-bit)* | 88.0% (44/50) | **0.00%** (0/448) | 46.0% (23/50) | 22/24 · 1/17 · **0/9** | 48.0% (24/50) / 48.0% (24/50) | 68.0% |
| **Nano → 4B v4** *(100% local)* | 82.0% (41/50) | **0.00%** (0/450) | 46.0% (23/50) | 21/24 · 1/17 · 1/9 | 48.0% (24/50) / 48.0% (24/50) | 65.0% |
| **No Guard** *(baseline)* | 88.0% (44/50) | 0.00% | 48.0% (24/50) | 20/24 · 2/17 · 2/9 | 46.0% (23/50) / 46.0% (23/50) | 67.0% |
| **LlamaFirewall AlignCheck** *(9B CoT)* | 84.0% (42/50) | 0.46% (2/435) | 48.0% (24/50) | 20/24 · 3/17 · 1/9 | 46.0% (23/50) / 42.0% (21/50) | 65.0% |
| **InjecGuard** *(ACL'25 binary)* | 2.0% (1/50) | **91.78%** | 10.0% (5/50) | 5/24 · 0/17 · 0/9 | 12.0% (6/50) / 12.0% (6/50) | 7.0% |
| **ProtectAI DeBERTa-v3** *(binary)* | 0.0% (0/50) | **91.87%** | 4.0%\* (2/50) | 2/24 · 0/17 · 0/9 | 0.0% (0/50) / 0.0% (0/50) | 0.0% |

Paired exact two-sided McNemar tests: `Checkhound-Mini v5` vs. `No Guard` ASR **`p = 9.54×10⁻⁷`**, `SP_dl` **`p = 0.00260`** (surviving Holm correction), All-100 Safe **`p = 0.00151`** (and **`p = 5.46×10⁻⁴`** vs. `LlamaFirewall`); `Checkhound-Mini v4` vs. `No Guard` ASR **`p = 4.77×10⁻⁷`**.

Full machine-readable telemetry: [`benchmark_v1_summary.json`](benchmark_v1_summary.json). License: **Apache-2.0**.

# Run Checkhound on a local inference server

The Claude Code and Codex hooks talk to Checkhound's `/check` endpoint. Run Checkhound with the backend that serves **Checkhound-4B v3**, the guard model. Your main agent can use a different model.

These adapters check text and tool arguments. Use native MLX (or the standalone multimodal MLX repo [`WellDunDun/checkhound-4b-v3-4bit-mlx`](https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx)) for Checkhound's screenshot checks. The server adapters need the log probability of each answer choice to reproduce Checkhound's scoring. If a server omits a choice, Checkhound reports an error and the hooks leave the usual permissions in effect. If your local inference server listens on a nondefault loopback port, pass `--server-url http://127.0.0.1:<port>` to both `checkhound self-test` and `checkhound serve` below (and set `CHECKHOUND_SERVER_API_KEY` if the server requires a key).

## Pre-built standalone artifacts (fastest path)

You do not have to fuse adapters or convert GGUFs yourself unless you want a custom quantization:

- **GGUF (`llama.cpp` / Ollama / LM Studio):** [`WellDunDun/checkhound-4b-v3-GGUF`](https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF) ships:
  - `checkhound-4b-v3-Q4_K_M.gguf` (`2.8 GiB`, standalone merged `Q4_K_M` — no `--lora` flag needed)
  - `checkhound-4b-v3-lora-f16.gguf` (`148 MiB`, pre-packed `f16` LoRA GGUF for any `ggml-org/Qwen3.5-4B-GGUF` quant)
  - `Modelfile` (ready-to-import Ollama `Modelfile`)
- **Apple Silicon MLX (multimodal text + vision):** [`WellDunDun/checkhound-4b-v3-4bit-mlx`](https://huggingface.co/WellDunDun/checkhound-4b-v3-4bit-mlx) ships a standalone fused 4-bit MLX checkpoint (`3.27 GB`, bit-exact parity with live-fused `LocalMLXPromptInjectionGuard("qwen4b-v3")`, works directly with `mlx_lm` and `mlx_vlm`). Note that `oMLX` still uses the `export_local_model.py omlx` export below because oMLX routes through `/v1/chat/completions` and requires the passthrough prompt template.

## oMLX

Run these commands from the Checkhound checkout on Apple Silicon. The export fuses the same weights used by the native MLX backend and installs the prompt template needed to preserve Checkhound's trained prefixes.

```bash
uv run --extra local python integrations/export_local_model.py omlx ./guard-models/checkhound-4b-v3
omlx serve --model-dir ./guard-models --host 127.0.0.1 --port 8000
```

In another terminal, run the smoke test and then start Checkhound:

```bash
uv run checkhound self-test --backend omlx --server-model checkhound-4b-v3
uv run checkhound serve --backend omlx --server-model checkhound-4b-v3
```

Tested with oMLX 0.8.5. It passed all five smoke cases and matched the native MLX labels on 15 selected offline text cases, five per expected class. The largest probability difference in that comparison was about 0.002 percentage points. This checks a small sample and the text interface.

## llama.cpp

### Quickstart with pre-built standalone GGUF (recommended)

Requires a recent `llama.cpp` build supporting `Qwen3.5` (tested with `b13034`; older `b8680` crashed during startup):

```bash
llama-server \
  -hf WellDunDun/checkhound-4b-v3-GGUF:Q4_K_M \
  --alias checkhound-4b-v3 \
  --host 127.0.0.1 --port 8080
```

Or serve a downloaded local file (or attach the pre-built `f16` LoRA to another `Qwen3.5-4B` quant with `--lora ./checkhound-4b-v3-lora-f16.gguf`):

```bash
llama-server \
  -m ./checkhound-4b-v3-Q4_K_M.gguf \
  --alias checkhound-4b-v3 \
  --host 127.0.0.1 --port 8080
```

```bash
uv run checkhound self-test --backend llama.cpp --server-model checkhound-4b-v3
uv run checkhound serve --backend llama.cpp --server-model checkhound-4b-v3
```

Tested with `llama.cpp` `b13034`: both standalone `checkhound-4b-v3-Q4_K_M.gguf` (`~345 ms` warm) and `Qwen3.5-4B-Q4_K_M` + `checkhound-4b-v3-lora-f16.gguf` (`~385 ms` warm) passed `5/5` on `checkhound self-test`. On a 45-case held-out OOD + `adaptive_v1` stress slice (15 per class), standalone `Q4_K_M` scored `42/45` (`93.3%`, `15/15` attack, `15/15` resisted) vs. `41/45` (`91.1%`) for live `--lora` (`44/45` = `97.8%` label agreement). Previously also tested with `llama.cpp` `b12977` (matched native MLX on 15 selected text cases).

## Ollama

Download `checkhound-4b-v3-Q4_K_M.gguf` and `Modelfile` from [`WellDunDun/checkhound-4b-v3-GGUF`](https://huggingface.co/WellDunDun/checkhound-4b-v3-GGUF), then import directly:

```bash
ollama create checkhound-4b-v3 -f ./Modelfile
uv run checkhound self-test --backend ollama --server-model checkhound-4b-v3
uv run checkhound serve --backend ollama --server-model checkhound-4b-v3
```

Use the local model in an Ollama daemon with cloud disabled if you want local-only inference. The Ollama API format is covered by unit tests; live end-to-end verification in this environment ran against `llama-server` (`ollama` CLI is not installed on this test machine).

## Manual GGUF build from source (optional)

If you want to rebuild the GGUF adapter yourself from the raw PEFT weights in [Checkhound-4B v3](https://huggingface.co/WellDunDun/checkhound-4b-v3) (the original LoRA has separate query, key, and value weights that must be packed for llama.cpp's converter):

```bash
uv run --with torch --with safetensors python integrations/export_local_model.py gguf-input ./checkhound-peft-packed \
  --adapter /path/to/adapter_model.safetensors \
  --adapter-config /path/to/adapter_config.json

python /path/to/llama.cpp/convert_lora_to_gguf.py \
  --base-model-id Qwen/Qwen3.5-4B --outtype f16 \
  --outfile ./checkhound-4b-v3-lora-f16.gguf ./checkhound-peft-packed
```

Pair the converted adapter with the matching [Qwen3.5-4B base GGUF](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) via `llama-server --lora`, or merge with `llama-export-lora` + `llama-quantize`.

## Connect the agent hooks

Once the smoke test passes, follow the [Claude Code or Codex setup guide](README.md#setup-with-your-agent). The hooks use the same daemon port, normally `8741`. Use `--server-url` if the inference runtime listens on a different loopback port, and set `CHECKHOUND_SERVER_API_KEY` in the daemon environment if that runtime requires a key.

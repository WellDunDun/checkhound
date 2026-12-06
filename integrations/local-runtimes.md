# Run Checkhound on a local inference server

The Claude Code and Codex hooks talk to Checkhound's `/check` endpoint. Run Checkhound with the backend that serves **Checkhound-4B v3**, the guard model. Your main agent can use a different model.

These adapters check text and tool arguments. Use native MLX for Checkhound's screenshot checks. The server adapters need the log probability of each answer choice to reproduce Checkhound's scoring. If a server omits a choice, Checkhound reports an error and the hooks leave the usual permissions in effect. If your local inference server listens on a nondefault loopback port, pass `--server-url http://127.0.0.1:<port>` to both `checkhound self-test` and `checkhound serve` below (and set `CHECKHOUND_SERVER_API_KEY` if the server requires a key).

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

## Prepare the GGUF adapter

The original LoRA has separate query, key, and value weights. Prepare them for the fused projection expected by the llama.cpp converter. Use the adapter weights and configuration from [Checkhound-4B v3](https://huggingface.co/WellDunDun/checkhound-4b-v3) and a llama.cpp source checkout with its conversion dependencies.

```bash
uv run --with torch --with safetensors python integrations/export_local_model.py gguf-input ./checkhound-peft-packed \
  --adapter /path/to/adapter_model.safetensors \
  --adapter-config /path/to/adapter_config.json

python /path/to/llama.cpp/convert_lora_to_gguf.py \
  --base-model-id Qwen/Qwen3.5-4B --outtype f16 \
  --outfile ./checkhound-4b-v3-adapter.gguf ./checkhound-peft-packed
```

Use the matching [Qwen3.5-4B base GGUF](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF). The adapter is a small set of weight changes and needs the base model.

## llama.cpp

```bash
llama-server -m /path/to/Qwen3.5-4B-Q4_K_M.gguf \
  --lora ./checkhound-4b-v3-adapter.gguf --alias checkhound-4b-v3 \
  --host 127.0.0.1 --port 8080
```

```bash
uv run checkhound self-test --backend llama.cpp --server-model checkhound-4b-v3
uv run checkhound serve --backend llama.cpp --server-model checkhound-4b-v3
```

Tested with llama.cpp b12977 and the Q4_K_M base. It passed all five smoke cases and matched native MLX on the same 15 selected text cases. The older b8680 build crashed during model startup on this machine.

## Ollama

Current Ollama requires a merged GGUF. Merge with llama.cpp's `llama-export-lora`, then import with a Modelfile. Allow room for the original GGUF, the merged output, and Ollama's model store.

```bash
llama-export-lora -m /path/to/Qwen3.5-4B-Q4_K_M.gguf \
  --lora ./checkhound-4b-v3-adapter.gguf -o ./checkhound-4b-v3-merged.gguf

printf 'FROM ./checkhound-4b-v3-merged.gguf\n' > ./Checkhound.Modelfile
ollama create checkhound-4b-v3 -f ./Checkhound.Modelfile
```

```bash
uv run checkhound self-test --backend ollama --server-model checkhound-4b-v3
uv run checkhound serve --backend ollama --server-model checkhound-4b-v3
```

Use the local model in an Ollama daemon with cloud disabled if you want local-only inference. The Ollama path is experimental pending live testing with the merged model. The adapter tests cover the API format. The local run stopped before merging because the output would take free disk space below the local check threshold.

## Connect the agent hooks

Once the smoke test passes, follow the [Claude Code or Codex setup guide](README.md#setup-with-your-agent). The hooks use the same daemon port, normally `8741`. Use `--server-url` if the inference runtime listens on a different loopback port, and set `CHECKHOUND_SERVER_API_KEY` in the daemon environment if that runtime requires a key.

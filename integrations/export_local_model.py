"""Prepare Checkhound-4B v3 for oMLX or llama.cpp's LoRA converter."""

import argparse
import json
from pathlib import Path

from checkhound.local_mlx import _resolve_plan_and_adapter


def export_omlx(output):
    from huggingface_hub import snapshot_download
    from mlx_lm.utils import save
    from checkhound.local_mlx import LocalMLXPromptInjectionGuard

    guard = LocalMLXPromptInjectionGuard("qwen4b-v3")
    base = Path(snapshot_download(guard.plan["mlx_repo"], revision=guard.plan["mlx_rev"]))
    config = json.loads((base / "config.json").read_text())
    # The scorer supplies the entire trained prompt, including assistant prefill.
    template = "{{ messages[0]['content'] }}"
    guard.tokenizer.chat_template = template
    save(output, base, guard.model, guard.tokenizer, config)
    (output / "chat_template.jinja").write_text(template)
    tokenizer_config_path = output / "tokenizer_config.json"
    tokenizer_config = json.loads(tokenizer_config_path.read_text())
    tokenizer_config["chat_template"] = template
    tokenizer_config_path.write_text(json.dumps(tokenizer_config, indent=2) + "\n")


def prepare_gguf(output, adapter_path, config_path):
    import torch
    from safetensors.torch import load_file, save_file

    _, adapter = _resolve_plan_and_adapter("qwen4b-v3", adapter_path)
    config = json.loads(Path(config_path).read_text())
    if config.get("use_rslora") or config.get("rank_pattern") or config.get("alpha_pattern"):
        raise ValueError("Expected the standard Checkhound-4B v3 LoRA configuration")
    tensors = load_file(adapter)
    marker = ".linear_attn.in_proj_q.lora_A.weight"
    layers = [name.removesuffix(marker) for name in tensors if name.endswith(marker)]
    if not layers:
        raise ValueError("Expected split Q, K, and V LoRA projections")
    for layer in layers:
        sourced = [f"{layer}.linear_attn.in_proj_{part}.lora_" for part in "qkv"]
        factors_a = [tensors.pop(name + "A.weight") for name in sourced]
        factors_b = [tensors.pop(name + "B.weight") for name in sourced]
        if any(a.shape[0] != config["r"] or b.shape[1] != config["r"]
               for a, b in zip(factors_a, factors_b, strict=True)):
            raise ValueError(f"Unexpected LoRA rank in {layer}")
        target = f"{layer}.linear_attn.in_proj_qkv.lora_"
        tensors[target + "A.weight"] = torch.cat(factors_a)
        # GGUF applies alpha/rank using the rank of each loaded tensor.
        tensors[target + "B.weight"] = torch.block_diag(*factors_b).float() * len(sourced)
    output.mkdir(parents=True)
    save_file(tensors, output / "adapter_model.safetensors")
    (output / "adapter_config.json").write_text(json.dumps(config, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="format", required=True)
    omlx = commands.add_parser("omlx")
    omlx.add_argument("output", type=Path)
    gguf = commands.add_parser("gguf-input")
    gguf.add_argument("output", type=Path)
    gguf.add_argument("--adapter")
    gguf.add_argument("--adapter-config", required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output must be a new directory")
    if args.format == "omlx":
        export_omlx(args.output)
    else:
        prepare_gguf(args.output, args.adapter, args.adapter_config)


if __name__ == "__main__":
    main()

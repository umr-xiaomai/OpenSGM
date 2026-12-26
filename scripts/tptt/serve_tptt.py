"""OpenAI-compatible /v1 server for a local TPTT (Titans) model.

Serves ``ffurfaro/Titans-Qwen2.5-1.5B`` (TPTT: parallel linearized attention,
delta-product operator, LoRA) loaded from a local snapshot, so the OpenSGM
``openai`` adapter can talk to it. One request = one full prompt (greedy decode,
no cross-request state: the linear-attention fast state is rebuilt per forward).

The upstream config has two defaults that reach for the gated
``meta-llama/Llama-3.2-1B`` repo (``base_model_name`` in config.json and the
``TpttConfig`` default argument, which ``__repr__`` triggers). ``--patch-config``
rewrites both to the local base snapshot before loading.

Run on the GPU host (TPTT venv with transformers==4.49, peft, einops):

    python scripts/tptt/serve_tptt.py --port 8020 --base-model /path/to/qwen2.5-1.5b
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from pathlib import Path

import torch
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

DEFAULT_REPO = Path("/home/xiaomai/opensgm_eval/models/titans-qwen2.5-1.5b")
DEFAULT_SUB = "lora_delta_product_m0.5_constant"
DEFAULT_BASE = Path("/home/xiaomai/opensgm_eval/models/qwen2.5-1.5b")
MODEL_ID = "titans-qwen2.5-1.5b"


def patch_local_paths(repo: Path, sub: str, base: Path) -> None:
    """Point the TPTT config/code defaults at the local Qwen2.5 snapshot."""
    base_str = str(base)
    config_path = repo / sub / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("base_model_name") != base_str:
        config["base_model_name"] = base_str
        config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    for path in (repo / "configuration_tptt.py", repo / sub / "configuration_tptt.py"):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        patched = text.replace(
            'base_model_name: str = "meta-llama/Llama-3.2-1B"',
            f"base_model_name: str = {json.dumps(base_str)}",
        )
        if patched != text:
            path.write_text(patched, encoding="utf-8")


class ChatRequest(BaseModel):
    model: str = MODEL_ID
    messages: list[dict]
    temperature: float | None = 0.0
    max_tokens: int | None = 32
    stream: bool = False


def build_app(model, tokenizer, max_new_cap: int) -> FastAPI:
    app = FastAPI(title="TPTT OpenAI-compatible server")
    lock = threading.Lock()
    stop_ids = []
    for token in ("<|im_end|>", "<|endoftext|>"):
        token_id = tokenizer.convert_tokens_to_ids(token)
        if isinstance(token_id, int) and token_id >= 0:
            stop_ids.append(token_id)

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "model": MODEL_ID, "device": str(next(model.parameters()).device)}

    @app.get("/v1/models")
    def models() -> dict:
        return {"object": "list", "data": [{"id": MODEL_ID, "object": "model", "owned_by": "ffurfaro"}]}

    @app.post("/v1/chat/completions")
    def chat(request: ChatRequest) -> dict:
        started = time.time()
        prompt_ids = tokenizer.apply_chat_template(
            request.messages,
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
        )
        if not isinstance(prompt_ids, torch.Tensor):
            prompt_ids = torch.tensor([prompt_ids])
        prompt_ids = prompt_ids.to(model.device)
        max_new = max(1, min(int(request.max_tokens or 32), max_new_cap))
        with lock, torch.no_grad():
            output = model.generate(
                input_ids=prompt_ids,
                max_new_tokens=max_new,
                do_sample=False,
                eos_token_id=stop_ids or None,
                pad_token_id=tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id,
            )
        reply = tokenizer.decode(output[0][prompt_ids.shape[1]:], skip_special_tokens=True).strip()
        elapsed = time.time() - started
        return {
            "id": f"chatcmpl-{int(started * 1000)}",
            "object": "chat.completion",
            "created": int(started),
            "model": MODEL_ID,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": reply},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": int(prompt_ids.shape[1]),
                "completion_tokens": int(output.shape[1] - prompt_ids.shape[1]),
                "total_tokens": int(output.shape[1]),
            },
            "elapsed_ms": round(elapsed * 1000, 1),
        }

    return app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", type=Path, default=DEFAULT_REPO)
    parser.add_argument("--subfolder", default=DEFAULT_SUB)
    parser.add_argument("--base-model", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--patch-config", action="store_true", default=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8020)
    parser.add_argument("--max-new-tokens", type=int, default=64)
    args = parser.parse_args(argv)

    if args.patch_config:
        patch_local_paths(args.repo, args.subfolder, args.base_model)

    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(args.repo / args.subfolder))
    model = AutoModelForCausalLM.from_pretrained(
        str(args.repo),
        subfolder=args.subfolder,
        trust_remote_code=True,
        torch_dtype=torch.bfloat16,
        device_map={"": 0},
    )
    model.eval()
    app = build_app(model, tokenizer, args.max_new_tokens)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Generic OpenAI-compatible /v1 server for a local HuggingFace causal LM.

Used for control runs on the OpenSGM benchmark (e.g. plain ``Qwen/Qwen2.5-1.5B``
next to a test-time-training variant of the same base). Standard transformers
chat template + greedy decoding; no cross-request state.

Run with the Adhara venv (torch + transformers + fastapi + uvicorn):

    python scripts/qwen/serve_hf.py --port 8021 \
        --model-path /home/xiaomai/opensgm_eval/models/qwen2.5-1.5b \
        --served-id qwen2.5-1.5b-base
"""

from __future__ import annotations

import argparse
import threading
import time
from pathlib import Path

import torch
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel


class ChatRequest(BaseModel):
    model: str = ""
    messages: list[dict]
    temperature: float | None = 0.0
    max_tokens: int | None = 32
    stream: bool = False


def build_app(model, tokenizer, served_id: str, max_new_cap: int) -> FastAPI:
    app = FastAPI(title="HF OpenAI-compatible control server")
    lock = threading.Lock()
    stop_ids: list[int] = []
    for token in ("<|im_end|>", "<|endoftext|>"):
        token_id = tokenizer.convert_tokens_to_ids(token)
        if isinstance(token_id, int) and token_id >= 0 and token_id not in stop_ids:
            stop_ids.append(token_id)
    pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "model": served_id, "device": str(next(model.parameters()).device)}

    @app.get("/v1/models")
    def models() -> dict:
        return {"object": "list", "data": [{"id": served_id, "object": "model", "owned_by": "local"}]}

    @app.post("/v1/chat/completions")
    def chat(request: ChatRequest) -> dict:
        started = time.time()
        encoded = tokenizer.apply_chat_template(
            request.messages,
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
        )
        prompt_ids = encoded.input_ids if hasattr(encoded, "input_ids") else encoded
        if not isinstance(prompt_ids, torch.Tensor):
            prompt_ids = torch.tensor([prompt_ids])
        prompt_ids = prompt_ids.to(model.device)
        max_new = max(1, min(int(request.max_tokens or 32), max_new_cap))
        with lock, torch.no_grad():
            output = model.generate(
                input_ids=prompt_ids,
                attention_mask=torch.ones_like(prompt_ids),
                max_new_tokens=max_new,
                do_sample=False,
                eos_token_id=stop_ids or None,
                pad_token_id=pad_id,
            )
        reply = tokenizer.decode(output[0][prompt_ids.shape[1]:], skip_special_tokens=True).strip()
        elapsed = time.time() - started
        return {
            "id": f"chatcmpl-{int(started * 1000)}",
            "object": "chat.completion",
            "created": int(started),
            "model": served_id,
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
    parser.add_argument("--model-path", type=Path, default=Path("/home/xiaomai/opensgm_eval/models/qwen2.5-1.5b"))
    parser.add_argument("--served-id", default="qwen2.5-1.5b-base")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8021)
    parser.add_argument("--max-new-tokens", type=int, default=64)
    args = parser.parse_args(argv)

    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(args.model_path))
    model = AutoModelForCausalLM.from_pretrained(
        str(args.model_path),
        torch_dtype=torch.bfloat16,
        device_map={"": 0},
    )
    model.eval()
    app = build_app(model, tokenizer, args.served_id, args.max_new_tokens)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

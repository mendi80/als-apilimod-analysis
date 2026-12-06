"""Local, single-process CellGemma inference server.

Run: python -m cellgemma_server.server
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from threading import Lock
from time import perf_counter

# The installed optional kernels package otherwise checks the Hub at startup.
# Use Transformers' original local PyTorch operations for this server process.
os.environ["DISABLE_KERNEL_MAPPING"] = "1"

import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from huggingface_hub import constants
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    Gemma4ForCausalLM,
    PreTrainedTokenizerBase,
)

from cellgemma_server.contracts import GenerationRequest, GenerationResponse

MODEL_ID = "google/cellgemma-e4b"


@dataclass
class ModelService:
    tokenizer: PreTrainedTokenizerBase
    model: Gemma4ForCausalLM
    lock: Lock = field(default_factory=Lock)

    @classmethod
    def load(cls) -> "ModelService":
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA is unavailable in the active Python environment.")
        if not torch.cuda.is_bf16_supported():
            raise RuntimeError("The GPU does not support bfloat16.")
        print(f"Loading {MODEL_ID} on {torch.cuda.get_device_name(0)}", flush=True)
        print(f"Hugging Face cache: {constants.HF_HUB_CACHE}", flush=True)
        tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, local_files_only=True)
        model: Gemma4ForCausalLM = AutoModelForCausalLM.from_pretrained(  # type: ignore[assignment]
            MODEL_ID, device_map="cuda:0", dtype=torch.bfloat16, local_files_only=True
        ).eval()  # type: ignore[no-untyped-call]  # PyTorch eval lacks type annotations.
        print(
            f"Model ready; GPU memory: {torch.cuda.memory_allocated() / 1024**3:.2f} GiB",
            flush=True,
        )
        return cls(tokenizer=tokenizer, model=model)

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        with self.lock, torch.inference_mode():
            started = perf_counter()
            wrapped = f"<bos><|turn>user\n{request.prompt}<turn|>\n<|turn>model\n"
            inputs = self.tokenizer(
                wrapped, return_tensors="pt", add_special_tokens=False
            ).to(self.model.device)
            input_tokens = int(inputs["input_ids"].shape[1])
            turn_end = self.tokenizer.convert_tokens_to_ids("<turn|>")
            end_ids = [self.tokenizer.eos_token_id, turn_end]
            options = (
                {"temperature": request.temperature} if request.temperature > 0 else {}
            )
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=request.max_new_tokens,
                do_sample=request.temperature > 0,
                pad_token_id=self.tokenizer.pad_token_id,
                eos_token_id=end_ids,
                **options,
            )
            token_ids: list[int] = outputs[0, input_tokens:].tolist()
            stop_reason = "stop" if token_ids and token_ids[-1] in end_ids else "length"
            return GenerationResponse(
                model=MODEL_ID,
                text=self.tokenizer.decode(token_ids, skip_special_tokens=True).strip(),
                input_tokens=input_tokens,
                output_tokens=len(token_ids),
                output_token_ids=token_ids,
                stop_reason=stop_reason,
                generation_seconds=round(perf_counter() - started, 3),
            )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.model_service = ModelService.load()
    yield
    del app.state.model_service


app = FastAPI(title="AI Cell local inference", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ready", "model": MODEL_ID}


@app.post("/generate")
def generate(request: GenerationRequest) -> GenerationResponse:
    if not request.prompt.strip():
        raise HTTPException(status_code=422, detail="Prompt must not be blank.")
    service: ModelService = app.state.model_service
    return service.generate(request)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, workers=1)

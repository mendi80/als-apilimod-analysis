"""Download CellGemma if necessary and verify that it loads on the GPU.

Run from the repository root: python -m cellgemma_server.load_model
"""

import torch
from huggingface_hub import constants
from transformers import AutoModelForCausalLM, AutoTokenizer


def main() -> None:
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable. Check the active PyTorch environment.")
    if not torch.cuda.is_bf16_supported():
        raise RuntimeError("This GPU does not support bfloat16.")

    model_id = "google/cellgemma-e4b"
    print(f"Model: {model_id}", flush=True)
    print(f"GPU: {torch.cuda.get_device_name(0)}", flush=True)
    print(f"Hugging Face cache: {constants.HF_HUB_CACHE}", flush=True)
    print(
        "Downloading missing files and loading the model; this can take a while.",
        flush=True,
    )

    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForCausalLM.from_pretrained(
        model_id, device_map="cuda:0", dtype=torch.bfloat16
    ).eval()  # type: ignore[no-untyped-call]  # PyTorch's eval lacks type annotations.

    print(f"Loaded tokenizer with {len(tokenizer):,} tokens.")
    print(f"Model loaded on: {model.device}")
    print(f"GPU memory allocated: {torch.cuda.memory_allocated() / 1024**3:.2f} GiB")


if __name__ == "__main__":
    main()

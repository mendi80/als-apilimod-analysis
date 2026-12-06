# Local CellGemma server

This FastAPI service runs [Google's CellGemma model](https://huggingface.co/google/cellgemma-e4b) from the Hugging Face cache. It serves token generation on `127.0.0.1:8000`.

## Setup

Use Python 3.11, a CUDA-enabled [PyTorch build](https://pytorch.org/get-started/locally/), and an NVIDIA GPU with bfloat16 support and sufficient VRAM for the model. Set `HF_HOME` before running these commands if you use a custom Hugging Face cache.

Run from the repository root. The first command after installation downloads missing model files and checks that the model loads. The server uses the cached files on subsequent launches.

```sh
python -m pip install -r cellgemma_server/requirements.txt
python -m cellgemma_server.load_model
python -m cellgemma_server.server
```

Check readiness at `http://127.0.0.1:8000/health`. The interactive API documentation at `http://127.0.0.1:8000/docs` lets you send `POST /generate` with a `prompt`, `max_new_tokens`, and `temperature`. The [model card](https://huggingface.co/google/cellgemma-e4b#best-practices) describes how to format a CellGemma prompt and interpret the generated tokens.

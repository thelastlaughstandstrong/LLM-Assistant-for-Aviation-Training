# Setup

Commands are for PowerShell on Windows x64, from the repository root, with the virtual environment active.

## Requirements

- Python 3.12 and Node.js 22.18 or later
- About 8 GB of free disk space
- A graphics driver with Vulkan support, or the slower CPU mode

## Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m scripts.setup_local_inference --models qwen3-4b-q4   # 4.3 GB, then a local conversion to Q4_K_M
npm --prefix frontend ci
npm --prefix frontend run build
```

Downloads are pinned and checked by SHA-256. They go to `runtime/` and `models/`, which are not in Git. The flight scenarios and the handbook index are included.

## Optional: install E8

E8 is available as a downloadable GGUF LoRA adapter and training record on [Hugging Face](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF). No retraining or separate base-model download is necessary beyond the normal setup above.

From the AeroTutor repository root, with the virtual environment active:

```powershell
python -m pip install huggingface_hub
hf download lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF adapter.gguf run.json `
    --revision 33755ec5efbf4190c31ba0365ae0cb540e16abd2 `
    --local-dir adapters/e8-main-20261228-1236
```

Alternatively, download [adapter.gguf](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF/resolve/33755ec5efbf4190c31ba0365ae0cb540e16abd2/adapter.gguf) and [run.json](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF/resolve/33755ec5efbf4190c31ba0365ae0cb540e16abd2/run.json) manually, keeping their filenames. Save both in:

```text
adapters/e8-main-20261228-1236/
    adapter.gguf
    run.json
```

The adapter's recorded SHA-256 is `293a3660504c56b674ca5b4aef5af97a579cf3ededeb0d0ca54b0ea743006fd8`. The inference server checks the adapter against its run record and the base model when it starts. The Hugging Face revision is pinned to the original E8 release.

## Run

```powershell
python -m scripts.run_inference_server     # terminal 1, wait for "Ready"
python -m backend.app                      # terminal 2
```

Open http://127.0.0.1:8000. API documentation is at http://127.0.0.1:8000/docs. Stop each program with Ctrl+C.

| Option of the inference server | Effect |
| --- | --- |
| `--base-only` | Does not load the E8 adapter |
| `--backend cpu` | Runs without a GPU; expect 15 seconds or more before a long prompt is answered |
| `--adapter NAME` | Always applies one adapter from `adapters/`. Set `AEROTUTOR_MODEL` to `qwen3-4b-q4+NAME` for the backend |

If you installed E8, the inference server should report `with E8 to choose from` and the model selector will offer E3 and E8. Without a valid adapter, E3 works as usual. The name of the selectable adapter is set in [`services/models.py`](../backend/app/services/models.py).

### Frontend development

With both programs running, `npm --prefix frontend run dev` starts Vite at http://127.0.0.1:5173. It shows changes at once and forwards requests to port 8000.

### Settings

Copy [`.env.example`](../.env.example) to `.env`, or set variables in the shell. Both programs read them.

| Variable | Default |
| --- | --- |
| `AEROTUTOR_MODEL` | `qwen3-4b-q4`; the names are in [`config.json`](../experiments/local_inference/config.json) |
| `AEROTUTOR_INFERENCE_URL` | `http://127.0.0.1:8081` |
| `AEROTUTOR_CONTEXT_SIZE`, `AEROTUTOR_MAX_OUTPUT_TOKENS` | 4096, 256 |
| `AEROTUTOR_TIMEOUT_SECONDS` | 120 |
| `AEROTUTOR_RETRIEVAL_ENABLED`, `AEROTUTOR_TELEMETRY_CONTEXT`, `AEROTUTOR_PASSAGE_LIMIT` | `true`, `history`, 3 |
| `AEROTUTOR_BACKEND_HOST`, `AEROTUTOR_BACKEND_PORT` | `127.0.0.1`, 8000 |

## Test

```powershell
python -m unittest discover -s tests -t .
npm --prefix frontend test
npm --prefix frontend run typecheck
```

No model or GPU is needed.

## Troubleshooting

| Problem | Solution |
| --- | --- |
| `inference_unavailable` | Start the inference server, or wait for "Ready" |
| `model_not_available` | Use the same `AEROTUTOR_MODEL` in both terminals |
| `adapter_not_available`, or E8 cannot be chosen | Check `adapters/e8-main-20261228-1236/`; terminal 1 states the reason |
| "Only 0 of N layers are on the GPU" | Update the graphics driver, or use `--backend cpu` |
| "The web page has not been built" | Run `npm --prefix frontend ci` and `npm --prefix frontend run build` |
| "Handbook search is off" in the log | Restore [`phak_ch8.json`](../data/indexes/phak_ch8.json) from the repository and restart the backend |
| Activation script is blocked | `Set-ExecutionPolicy -Scope Process RemoteSigned` |
| Port 8000 or 8081 is in use | Close the other program, or change the port in the settings |

**GPU stalls with an adapter.** The integrated GPU hung in 5 of about 85 requests with an untrained test adapter, and in 1 of 44 with the E8 pilot adapter. The two main adapters had none in the development, validation and held-out runs. The cause is unknown. If it happens, use `--base-only` or `--backend cpu`.

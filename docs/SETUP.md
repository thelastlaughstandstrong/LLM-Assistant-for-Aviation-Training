# Setup

`Setup.bat` and `Start.bat` install and launch AeroTutor with both models, E3 and E8. The commands below are the alternative, for PowerShell on Windows x64, from the repository root, with the virtual environment active.

## Requirements

- Python 3.12 and Node.js 22.18 or later
- About 8 GB of free disk space
- A graphics driver with Vulkan support, or the slower CPU mode

## Setup.bat and Start.bat

**`Setup.bat`** checks Python and Node.js, then runs the commands under [Install](#install). Run it again after an update or an error: valid downloads and installed packages are kept, and only the web page is always rebuilt. If the download of E8 or of the search model fails, setup warns and continues: AeroTutor then works with E3 alone, or searches the handbook by words only.

**`Start.bat`** starts the inference server, the handbook search and the backend, waits until they are ready and opens the browser. After setup, no internet is needed. It uses the [settings](#settings) below.

- **To stop:** close the window, or press Ctrl+C and then Y.
- **If a program already runs,** it is used, not started again. The exception is a backend from another AeroTutor folder: nothing starts, nothing is stopped, and a message explains the conflict. If another program has the port, nothing starts and the message says how to find it.
- **Logs** are in `logs/`: `start-inference.log`, `start-embedding.log` and `start-backend.log`.

**What was tested:** both files were tested on one Windows 11 laptop that already had Python, Node.js and the finished model file. Setup installed everything else from scratch. Two cases have not been tested with these files: the full 4.3 GB model download with its conversion, and installation on a PC that never had AeroTutor.

| Option | Effect |
| --- | --- |
| `Start.bat --backend cpu` | Runs without a GPU, more slowly |
| `Start.bat --base-only` | Does not load the E8 adapter |
| `Start.bat --no-browser` | Does not open the browser |

## Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m scripts.setup_local_inference --models qwen3-4b-q4   # 4.3 GB, then a local conversion to Q4_K_M
python -m scripts.setup_local_inference --e8-only              # E8 adapter, 66 MB
python -m scripts.setup_local_inference --embedding-only       # handbook search by meaning, 37 MB
npm --prefix frontend ci
npm --prefix frontend run build
```

Downloads are pinned and checked by SHA-256. They go to `runtime/`, `models/` and `adapters/`, which are not in Git. The flight scenarios and the handbook index are included.

## Install E8 by hand

This is only needed if the automatic download fails. E8 is a GGUF LoRA adapter with its training record on [Hugging Face](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF). No retraining or separate base-model download is necessary beyond the normal setup above.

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
python -m scripts.run_embedding_server     # terminal 3, optional
```

The embedding server runs on the CPU and needs about 60 MB of memory. On its first start, it makes the vectors of the 98 passages in about 5 seconds. Without it, the backend searches the handbook by words only, says so under "Sources and evidence" of each answer and in its log, and tries again after 15 seconds.

Open http://127.0.0.1:8000. API documentation is at http://127.0.0.1:8000/docs. Stop each program with Ctrl+C.

| Option of the inference server | Effect |
| --- | --- |
| `--base-only` | Does not load the E8 adapter |
| `--backend cpu` | Runs without a GPU; expect 15 seconds or more before a long prompt is answered |
| `--adapter NAME` | Always applies one adapter from `adapters/`. Set `AEROTUTOR_MODEL` to `qwen3-4b-q4+NAME` for the backend |

With E8 installed, the inference server reports `with E8 to choose from` and the model selector offers E3 and E8. Without a valid adapter, E3 works as usual. The name of the selectable adapter is set in [`services/models.py`](../backend/app/services/models.py).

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
| `AEROTUTOR_RETRIEVAL_METHOD` | `hybrid`, or `bm25` for words only |
| `AEROTUTOR_EMBEDDING_URL` | `http://127.0.0.1:8082` |
| `AEROTUTOR_EVIDENCE_CHECK` | `model`. `rules` takes no noticeable time, but refuses more questions that the chapter answers; recommended with `--backend cpu`. `off` lets the model answer without a check. See [Evidence checks](EVIDENCE.md) |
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
| `adapter_not_available`, or E8 cannot be chosen | Run `Setup.bat` again, or `python -m scripts.setup_local_inference --e8-only`. If a file has the wrong hash, delete it from `adapters/e8-main-20261228-1236/` first. Then restart AeroTutor |
| "Only 0 of N layers are on the GPU" | Update the graphics driver, or use `--backend cpu`, also with `Start.bat` |
| `Setup.bat` does not find Python 3.12 | `winget install -e --id Python.Python.3.12`. Other versions can stay installed |
| Windows warns about the `.bat` files | They come from the internet and are not signed. Read them first, or use the manual commands |
| "The web page has not been built" | Run `npm --prefix frontend ci` and `npm --prefix frontend run build` |
| "Handbook search is off" in the log | Restore [`phak_ch8.json`](../data/indexes/phak_ch8.json) from the repository and restart the backend |
| "words only" under "Sources and evidence" | The reason is beside it. Usually `python -m scripts.setup_local_inference --embedding-only` and a restart help |
| Activation script is blocked | `Set-ExecutionPolicy -Scope Process RemoteSigned` |
| Port 8000, 8081 or 8082 is in use | Close the other program, or change the port in the settings. `Get-Process -Id (Get-NetTCPConnection -LocalPort 8000 -State Listen).OwningProcess` finds it |

**GPU stalls with an adapter.** The integrated GPU hung in 5 of about 85 requests with an untrained test adapter, and in 1 of 44 with the E8 pilot adapter. The two main adapters had none in the development, validation and held-out runs. The cause is unknown. If it happens, use `--base-only` or `--backend cpu`.

"""Start the local inference server and keep it running until Ctrl+C.

    python -m scripts.run_inference_server
    python -m scripts.run_inference_server --base-only
    python -m scripts.run_inference_server --model qwen3-4b-q4 --adapter pilot-20270101-1200

The model, port and context length come from the same AEROTUTOR_ settings as the
backend. Start this in its own terminal, before the backend.

Without options, the aviation adapter (E8) is loaded beside the base model and switched off.
The backend then asks either model, one request at a time. If the adapter is missing or
damaged, or with --base-only, only the base model is served.

With --adapter, that adapter always applies. The server reports the name "model+adapter".
Set AEROTUTOR_MODEL to that name for the backend, so that an answer is never credited to the wrong model.
"""

from __future__ import annotations

import argparse
import time

from backend.app.config import load_settings
from backend.app.llm.adapters import AdapterError, adapter_alias, find_adapter
from backend.app.llm.client import LlamaCppClient, LLMError
from backend.app.llm.server import LlamaServer, ServerError
from backend.app.services.models import BASE_MODEL, CHOICES
from experiments.local_inference.common import LOG_DIR, adapters_dir, executable, load_config, models_dir


def main() -> None:
    settings, config = load_settings(), load_config()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=settings.model,
                        help="overrides AEROTUTOR_MODEL; the backend must use the same name")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--adapter", help="name of a folder in adapters/; always applied")
    choice.add_argument("--base-only", action="store_true", help="do not load E8")
    parser.add_argument("--backend", choices=["vulkan", "cpu"], default="vulkan")
    arguments = parser.parse_args()
    if arguments.model not in config["models"]:
        raise SystemExit(f"Unknown model {arguments.model!r}. "
                         f"Choose from: {', '.join(config['models'])}")
    model = config["models"][arguments.model]
    alias, adapters, switchable = arguments.model, [], False
    if arguments.adapter:
        try:
            adapters = [find_adapter(adapters_dir(), arguments.adapter, model["original_model"])]
        except AdapterError as error:
            raise SystemExit(f"Could not use the adapter: {error}") from None
        alias = adapter_alias(arguments.model, arguments.adapter)
    elif arguments.model == BASE_MODEL and not arguments.base_only:
        try:
            adapters = [find_adapter(adapters_dir(), CHOICES["E8"].adapter, model["original_model"])]
            switchable = True
        except AdapterError as error:
            print(f"The aviation model (E8) is not available: {error}", flush=True)
    server = LlamaServer(
        executable=executable(config, arguments.backend),
        model=models_dir() / model["file"],
        log_file=LOG_DIR / f"serve-{alias}.log",
        backend=arguments.backend,
        context_size=settings.context_size,
        threads=config["server"]["threads"],
        port=settings.inference_port,
        alias=alias,
        adapters=adapters,
        template_options=model["template_options"],
    )
    print(f"Loading {alias} ({arguments.backend}) ...", flush=True)
    try:
        with server:
            if switchable:  # the server applies a loaded adapter unless it is told otherwise
                LlamaCppClient(server.port, settings.context_size).set_adapter_scale(0.0)
            print(f"Ready after {server.load_time:.1f} s at http://127.0.0.1:{server.port}"
                  f"{', with E8 to choose from' if switchable else ''}. "
                  "Press Ctrl+C to stop.", flush=True)
            while server.process.poll() is None:
                time.sleep(0.5)
            raise SystemExit(f"The inference server stopped unexpectedly. See {server.log_file}.")
    except (ServerError, LLMError) as error:
        raise SystemExit(f"Could not start: {error}") from None
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()

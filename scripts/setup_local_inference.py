"""Download the pinned llama.cpp build and models, and verify every file.

Run from the repository root:
    python -m scripts.setup_local_inference
    python -m scripts.setup_local_inference --models qwen3-4b-q4
    python -m scripts.setup_local_inference --e8-only
    python -m scripts.setup_local_inference --embedding-only

Files that are already present and valid are not downloaded again.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import IO

from backend.app.rag.embeddings import MODEL as EMBEDDING_MODEL
from backend.app.services.models import CHOICES
from experiments.local_inference.common import (
    adapters_dir, executable, load_config, models_dir, runtime_dir,
)


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def copy_with_progress(source: IO[bytes], target: IO[bytes], total: int) -> None:
    done, step = 0, 200 * 1024 * 1024  # one line for every 200 MB
    while block := source.read(1024 * 1024):
        target.write(block)
        done += len(block)
        if done % step < len(block):
            print(f"          {done / 1e6:,.0f} of {total / 1e6:,.0f} MB", flush=True)


def fetch(url: str, target: Path, expected: str) -> None:
    """Download to a temporary name and keep the file only if its hash matches."""
    if target.exists():
        if sha256(target) == expected:
            print(f"ok        {target.name}")
            return
        raise SystemExit(f"{target.name} exists but its hash is wrong. Remove it and retry.")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    print(f"download  {target.name}")
    try:
        with urllib.request.urlopen(url, timeout=60) as response, partial.open("wb") as file:
            copy_with_progress(response, file, int(response.headers.get("Content-Length") or 0))
    except OSError as error:
        partial.unlink(missing_ok=True)
        raise SystemExit(f"{target.name}: the download failed ({error}). Check the internet "
                         "connection and the disk space, then retry.") from None
    if sha256(partial) != expected:
        partial.unlink()
        raise SystemExit(f"{target.name}: downloaded file has the wrong hash.")
    partial.replace(target)


def extract(archive: Path, target: Path) -> None:
    if target.exists():
        return
    partial = target.with_name(target.name + ".part")  # an interrupted run must not look complete
    shutil.rmtree(partial, ignore_errors=True)
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            if not (partial / name).resolve().is_relative_to(partial.resolve()):
                raise SystemExit(f"Unsafe path in {archive.name}: {name}")
        bundle.extractall(partial)
    partial.replace(target)


def check_quantised(path: Path, expected: str) -> None:
    """A warning, not an error: another processor might round differently."""
    if sha256(path) == expected:
        print(f"ok        {path.name} (made locally, same as the recorded file)")
    else:
        print(f"WARNING   {path.name} differs from the recorded file. It can be used for trying "
              "the application, but answers may differ from the published examples.")


def quantise(config: dict, name: str) -> None:
    model = config["models"][name]
    source = models_dir() / config["models"][model["quantised_from"]]["file"]
    target = models_dir() / model["file"]
    if target.exists():
        check_quantised(target, model["sha256"])
        return
    if not source.exists():
        raise SystemExit(f"{name} is made from {model['quantised_from']}; get that model first.")
    print(f"quantise  {target.name}")
    partial = target.with_name(target.name + ".part")
    subprocess.run(
        [str(executable(config, "cpu", "llama-quantize")), "--allow-requantize",
         str(source), str(partial), model["quantisation"]],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    partial.replace(target)
    check_quantised(target, model["sha256"])


def fetch_e8(config: dict) -> None:
    name = CHOICES["E8"].adapter
    adapter = config["adapters"][name]
    for file, expected in adapter["files"].items():
        fetch(adapter["base_url"] + file, adapters_dir() / name / file, expected)


def main() -> None:
    config = load_config()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", nargs="*", choices=list(config["models"]),
                        default=list(config["models"]), help="models to set up (default: all)")
    parser.add_argument("--e8-only", action="store_true",
                        help="download only the E8 adapter (66 MB), which E3 does not need")
    parser.add_argument("--embedding-only", action="store_true",
                        help="download only the model (37 MB) that searches the handbook by meaning")
    arguments = parser.parse_args()
    if arguments.embedding_only:
        fetch(EMBEDDING_MODEL["url"], models_dir() / EMBEDDING_MODEL["file"],
              EMBEDDING_MODEL["sha256"])
        return
    if arguments.e8_only:
        fetch_e8(config)
        return
    if sys.platform != "win32":
        raise SystemExit("The pinned builds are for Windows x64.")

    runtime = config["runtime"]
    for variant in runtime["variants"].values():
        archive = runtime_dir() / "downloads" / variant["archive"]
        fetch(runtime["base_url"] + variant["archive"], archive, variant["sha256"])
        extract(archive, runtime_dir() / variant["directory"])
    # Downloads first: local quantisation needs its source file, but only until it is done.
    sources = {config["models"][n].get("quantised_from") for n in arguments.models
               if not (models_dir() / config["models"][n]["file"]).exists()} - {None}
    for name in sorted({*arguments.models, *sources}, key=lambda n: "quantised_from" in config["models"][n]):
        model = config["models"][name]
        if "quantised_from" in model:
            quantise(config, name)
        else:
            fetch(model["url"], models_dir() / model["file"], model["sha256"])


if __name__ == "__main__":
    main()

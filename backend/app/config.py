"""Settings for the backend, read from environment variables or a `.env` file.

Every name starts with AEROTUTOR_, for example AEROTUTOR_MODEL. A real
environment variable takes priority over `.env`. API clients cannot change any
of these values.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.app.llm.client import GenerationSettings
from backend.app.services.copilot import TelemetryContext
from backend.app.services.evidence import EvidenceCheck

ROOT = Path(__file__).resolve().parents[2]
# Tells two copies of AeroTutor on one computer apart, without showing where they are.
INSTALLATION = hashlib.sha256(str(ROOT).lower().encode()).hexdigest()[:12]
EMBEDDING_INDEX = ROOT / "data" / "embeddings" / "phak_ch8.bge-small-q8.json"  # not in Git
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AEROTUTOR_", env_file=ROOT / ".env", extra="ignore", frozen=True
    )

    # Name of the model that the inference server must be running.
    model: str = Field("qwen3-4b-q4", min_length=1)
    inference_url: str = "http://127.0.0.1:8081"
    context_size: int = Field(4096, ge=512)
    timeout_seconds: float = Field(120.0, gt=0)

    max_output_tokens: int = Field(256, ge=1)
    temperature: float = Field(0.0, ge=0, le=2)
    top_p: float = Field(1.0, gt=0, le=1)
    top_k: int = Field(1, ge=0)
    min_p: float = Field(0.0, ge=0, le=1)
    repeat_penalty: float = Field(1.0, gt=0)
    seed: int = 42

    # What the model may see when it answers questions about a replay. These switches
    # exist for controlled comparisons, and API clients cannot change them.
    retrieval_enabled: bool = True
    telemetry_context: TelemetryContext = TelemetryContext.HISTORY
    passage_limit: int = Field(3, ge=1, le=10)
    # "hybrid" uses BM25 alone while the embedding server does not answer.
    retrieval_method: Literal["hybrid", "bm25"] = "hybrid"
    embedding_url: str = "http://127.0.0.1:8082"
    # Whether the passages are checked before the model answers: by the base model (rules take over
    # if it fails), by rules, or not at all. See docs/EVIDENCE.md.
    evidence_check: EvidenceCheck = EvidenceCheck.MODEL

    backend_host: str = "127.0.0.1"
    backend_port: int = Field(8000, ge=1, le=65535)

    @field_validator("inference_url", "embedding_url")
    @classmethod
    def _local_http_address(cls, value: str) -> str:
        """Trainee text must not leave this computer, so only local servers are allowed."""
        parts = urlsplit(value)
        if (parts.scheme != "http" or parts.hostname not in LOOPBACK_HOSTS
                or parts.port is None or parts.path not in ("", "/")
                or parts.query or parts.fragment or parts.username):
            raise ValueError("must look like http://127.0.0.1:8081 and point to this computer")
        return value

    @model_validator(mode="after")
    def _room_for_a_prompt(self) -> Settings:
        if self.max_output_tokens >= self.context_size:
            raise ValueError("max_output_tokens must be smaller than context_size")
        return self

    @property
    def inference_host(self) -> str:
        return urlsplit(self.inference_url).hostname or LOOPBACK_HOSTS[0]

    @property
    def inference_port(self) -> int:
        return urlsplit(self.inference_url).port or 0

    @property
    def embedding_port(self) -> int:
        return urlsplit(self.embedding_url).port or 0

    def generation(self) -> GenerationSettings:
        return GenerationSettings(
            max_tokens=self.max_output_tokens,
            temperature=self.temperature,
            top_p=self.top_p,
            top_k=self.top_k,
            min_p=self.min_p,
            repeat_penalty=self.repeat_penalty,
            seed=self.seed,
        )


def load_settings() -> Settings:
    """For programs started by a person: name each invalid setting, then exit."""
    try:
        return Settings()
    except ValidationError as error:
        problems = [
            "Invalid setting AEROTUTOR_" + "_".join(str(part) for part in item["loc"]).upper()
            + f": {item['msg']}" if item["loc"] else f"Invalid settings: {item['msg']}"
            for item in error.errors()
        ]
        raise SystemExit("\n".join(problems)) from None

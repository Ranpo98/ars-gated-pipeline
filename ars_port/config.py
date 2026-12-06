"""Global configuration. Environment variables take priority; .env is loaded automatically."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - not fatal when dotenv is missing
    pass


@dataclass(frozen=True)
class Settings:
    openai_api_key: str | None = field(
        default_factory=lambda: os.getenv("OPENAI_API_KEY")
    )
    model: str = field(default_factory=lambda: os.getenv("ARS_MODEL", "gpt-5.5"))
    # Optional reasoning effort for reasoning models (e.g. "low", "medium", "high")
    reasoning_effort: str | None = field(
        default_factory=lambda: os.getenv("ARS_REASONING_EFFORT") or None
    )
    # Set ARS_OMIT_TEMPERATURE=1 for models that reject a custom temperature
    omit_temperature: bool = field(
        default_factory=lambda: os.getenv("ARS_OMIT_TEMPERATURE", "") in ("1", "true", "yes")
    )
    s2_api_key: str | None = field(default_factory=lambda: os.getenv("S2_API_KEY") or None)
    s2_base_url: str = "https://api.semanticscholar.org/graph/v1"
    # Hard cap on revision loops
    max_revision_loops: int = 2

    @property
    def has_openai(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def live(self) -> bool:
        """Live model calls: an OpenAI key, or a LiteLLM model (its provider key is read by LiteLLM)."""
        return self.has_openai or self.model.startswith("litellm/")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

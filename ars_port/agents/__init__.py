"""Unified agent registry (38 agents, 4 teams).

Lazy construction: the openai-agents Agent is instantiated only when build_agent() is called,
so this module can be imported without an API key for offline unit tests of the safeguards.
"""
from __future__ import annotations

import json
from functools import lru_cache

from ._base import AgentSpec
from .academic_paper import ACADEMIC_PAPER
from .deep_research import DEEP_RESEARCH
from .pipeline import PIPELINE
from .reviewer import REVIEWER

TEAMS: dict[str, dict[str, AgentSpec]] = {
    "deep_research": DEEP_RESEARCH,
    "academic_paper": ACADEMIC_PAPER,
    "reviewer": REVIEWER,
    "pipeline": PIPELINE,
}

# Flat registry: key -> AgentSpec
REGISTRY: dict[str, AgentSpec] = {
    k: v for team in TEAMS.values() for k, v in team.items()
}


def list_agents() -> dict[str, list[str]]:
    return {team: list(specs) for team, specs in TEAMS.items()}


def get_spec(key: str) -> AgentSpec:
    if key not in REGISTRY:
        raise KeyError(f"Unknown agent: {key} (available: {sorted(REGISTRY)})")
    return REGISTRY[key]


@lru_cache(maxsize=None)
def build_agent(key: str):
    """Build and cache an agent (by key)."""
    return get_spec(key).build()


def agent_count() -> int:
    return len(REGISTRY)


def prompt_bundle() -> str:
    """Canonical text of every agent's prompt and output contract, for the reproducibility record."""
    return json.dumps(
        [{"key": s.key, "name": s.name, "role": s.role, "instructions": s.instructions,
          "output_type": s.output_type.__name__ if s.output_type else None,
          "temperature": s.temperature} for _, s in sorted(REGISTRY.items())],
        ensure_ascii=False, sort_keys=True,
    )


__all__ = [
    "TEAMS",
    "REGISTRY",
    "list_agents",
    "get_spec",
    "build_agent",
    "agent_count",
    "prompt_bundle",
]

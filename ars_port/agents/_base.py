"""Agent construction helpers.

Constructing an Agent does not trigger an API call (only Runner.run does), so the whole
registry can be imported even without OPENAI_API_KEY (convenient for offline unit tests of the
mechanism layer).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..config import get_settings

try:
    from agents import Agent, ModelSettings
    from openai.types.shared import Reasoning

    _HAS_SDK = True
except Exception:  # pragma: no cover
    Agent = object  # type: ignore
    ModelSettings = None  # type: ignore
    _HAS_SDK = False


@dataclass(frozen=True)
class AgentSpec:
    """Declarative agent definition, lazily instantiated as an openai-agents Agent."""

    key: str
    name: str
    role: str
    instructions: str
    output_type: Any | None = None
    temperature: float = 0.3

    def build(self) -> "Agent":
        if not _HAS_SDK:
            raise RuntimeError("openai-agents is not installed; cannot build the Agent")
        s = get_settings()
        kwargs: dict[str, Any] = dict(
            name=self.name,
            instructions=self.instructions,
            model=s.model,
        )
        if self.output_type is not None:
            kwargs["output_type"] = self.output_type
        if ModelSettings is not None:
            if s.reasoning_effort:
                # Reasoning models take an effort level and do not accept a custom temperature
                kwargs["model_settings"] = ModelSettings(
                    reasoning=Reasoning(effort=s.reasoning_effort)
                )
            elif not s.omit_temperature:
                kwargs["model_settings"] = ModelSettings(temperature=self.temperature)
        return Agent(**kwargs)


# Common prefix for all agents: injects the ARS design philosophy
PHILOSOPHY = (
    "You are a specialist agent in the ARS (Academic Research Skills) pipeline. "
    "Core principles: the AI is the copilot, not the pilot; expose uncertainty rather than "
    "fabricate; every claim must be traceable to a source, and when a source is missing, "
    "mark it [MATERIAL GAP] instead of filling it in from memory; "
    "never concede easily just to seem cooperative.\n\n"
)


def spec(
    key: str,
    name: str,
    role: str,
    body: str,
    *,
    output_type: Any | None = None,
    temperature: float = 0.3,
) -> AgentSpec:
    return AgentSpec(
        key=key,
        name=name,
        role=role,
        instructions=PHILOSOPHY + f"[ROLE] {role}\n\n{body}",
        output_type=output_type,
        temperature=temperature,
    )

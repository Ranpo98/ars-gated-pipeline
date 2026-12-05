"""Local fake model for the real SDK Runner. No network and no live model.

Agent outputs are scripted; each one still passes through Runner and is validated
against the agent's strict output schema.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from agents import Model, ModelResponse, Usage
from openai.types.responses import ResponseOutputMessage, ResponseOutputText
from pydantic import BaseModel

from .runner import stub_output


class FakeModels:
    """Gives each agent a fake model. Use as AgentRunner(model_for=FakeModels(...)).

    overrides maps an agent key to its output for every call, or "key#2" to the output
    of that agent's 2nd call only. Agents without an override return the clean stub.
    """

    def __init__(self, overrides: dict[str, Any] | None = None):
        self.overrides = overrides or {}
        self.calls: Counter[str] = Counter()

    def __call__(self, agent_key: str) -> Model:
        return _FakeModel(self, agent_key)

    def output_for(self, agent_key: str, input_text: str) -> str:
        self.calls[agent_key] += 1
        nth_call = f"{agent_key}#{self.calls[agent_key]}"
        output = self.overrides.get(nth_call, self.overrides.get(agent_key))
        if output is None:
            output = stub_output(agent_key, input_text)
        return output.model_dump_json() if isinstance(output, BaseModel) else str(output)


class _FakeModel(Model):
    def __init__(self, models: FakeModels, agent_key: str):
        self.models = models
        self.agent_key = agent_key

    async def get_response(self, system_instructions, input, *args, **kwargs) -> ModelResponse:
        text = input if isinstance(input, str) else str(input[-1].get("content", ""))
        message = ResponseOutputMessage(
            id="fake-message", type="message", role="assistant", status="completed",
            content=[ResponseOutputText(
                type="output_text", annotations=[],
                text=self.models.output_for(self.agent_key, text),
            )],
        )
        return ModelResponse(output=[message], usage=Usage(), response_id=None)

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError("The fake model does not stream")

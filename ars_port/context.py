"""Writer input marker check and shared run context.

ARS iron rule: no agent that is "reading Layer1/2 input and producing Layer1/2 output"
may have Layer3 material (scoring rubric / gold labels / reference answers) in its context window.

Each writer and reviewer uses a separate Runner.run call. The writer input is checked for
known Layer3 markers. This is a limited string check, not proof against every possible leak.
This context object is passed to Runner.run and does not store Layer3 material.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from .state import StateTracker


class Layer(IntEnum):
    RAW = 1          # Raw input: user query, unverified retrieval results. Untrusted by default.
    VERIFIED = 2     # Artifacts that passed the integrity gate. Downstream may treat them as provisionally reliable.
    GROUND_TRUTH = 3 # rubric / gold labels / reference answers. An epistemic firewall.


class IsolationBreach(RuntimeError):
    """Layer3 material was detected about to enter the writer context: hard block."""


@dataclass
class PipelineContext:
    """Shared application state passed to Runner.run(context=...).

    Holds only Layer1/2 dependencies and tool clients. **Never** holds rubric/gold (Layer3).
    """

    paper_id: str
    tracker: StateTracker
    s2_client: Any = None  # SemanticScholarClient (injected at runtime)

    # Call counters, used to show that the writer and reviewer are called separately
    writer_calls: int = 0
    reviewer_calls: int = 0


# Fingerprints of Layer3 material: if one appears in a writer's input, it is a leak
_GROUND_TRUTH_MARKERS = (
    "rubric",
    "scoring criteria",
    "gold label",
    "gold standard",
    "reference answer",
    "answer key",
    "expected score",
    "decision threshold",
    "ground truth",
    "calibration set",
)


def assert_no_ground_truth(text: str, *, where: str = "writer input") -> None:
    """Raise IsolationBreach if a known Layer3 marker appears in writer input."""
    low = text.lower()
    hits = [m for m in _GROUND_TRUTH_MARKERS if m.lower() in low]
    if hits:
        raise IsolationBreach(
            f"Three-layer isolation violation: Layer3 fingerprints {hits} detected about to enter {where}. "
            f"A writer agent must never see the scoring criteria or reference answers."
        )

"""Writer input Layer3 fingerprint check and shared run context.

ARS iron rule: no agent that is "reading Layer1/2 input and producing Layer1/2 output"
may have Layer3 material (scoring rubric / gold labels / reference answers) in its context window.

Each writer and reviewer uses a separate Runner.run call. The writer input is checked for
known pipeline rubric fingerprints and registered Layer3 text. Paraphrased leaks can pass.
This context object is passed to Runner.run and does not store Layer3 material.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from .mechanisms.integrity_gate import DECISION_THRESHOLDS, RUBRIC_WEIGHTS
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


_WEIGHT_DIGITS = tuple(f"{weight:.2f}"[2:] for weight in RUBRIC_WEIGHTS)
_REVIEWER_WEIGHTS = re.compile(
    r"\s*/\s*".join(
        rf"(?<!\w){dimension}\s*0?\s*\.\s*{digits}(?!\d)"
        for dimension, digits in zip("OMECW", _WEIGHT_DIGITS)
    ),
    re.IGNORECASE,
)
_FORMULA_TERMS = tuple(
    re.compile(rf"(?<!\w){dimension}\s*\*\s*0?\s*\.\s*{digits}(?!\d)", re.IGNORECASE)
    for dimension, digits in zip("OMECW", _WEIGHT_DIGITS)
)
_WEIGHT_TUPLE = re.compile(
    r"(?<![\d.])" + r"\s*,\s*".join(rf"0\s*\.\s*{digits}" for digits in _WEIGHT_DIGITS)
    + r"(?!\d)"
)
_RUBRIC_IDENTIFIER = re.compile(r"\bRUBRIC\s*_\s*WEIGHTS\b", re.IGNORECASE)

(accept_min, accept), (minor_min, minor), (major_min, major) = DECISION_THRESHOLDS
_DECISION_BANDS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    rf">\s*=\s*{accept_min}\s*{accept}\b",
    rf"(?<!\d){minor_min}\s*-\s*{accept_min - 1}\s*{minor}\b",
    rf"(?<!\d){major_min}\s*-\s*{minor_min - 1}\s*{major}\b",
    rf"<\s*{major_min}\s*Reject\b",
))

_REGISTERED_LAYER3_TEXTS: set[str] = set()


def register_layer3_text(text: str) -> None:
    """Register a Layer3 excerpt of at least 40 normalized characters for exact matching."""
    normalized = " ".join(text.casefold().split())
    if len(normalized) < 40:
        raise ValueError("Layer3 excerpts must contain at least 40 normalized characters")
    _REGISTERED_LAYER3_TEXTS.add(normalized)


def assert_no_ground_truth(text: str, *, where: str = "writer input") -> None:
    """Raise IsolationBreach for known pipeline Layer3 fingerprints in writer input."""
    hits = []
    if _RUBRIC_IDENTIFIER.search(text):
        hits.append("RUBRIC_WEIGHTS")
    if _REVIEWER_WEIGHTS.search(text) or _WEIGHT_TUPLE.search(text):
        hits.append("rubric weights")
    if sum(bool(term.search(text)) for term in _FORMULA_TERMS) >= 2:
        hits.append("weighted score formula")
    if sum(bool(band.search(text)) for band in _DECISION_BANDS) >= 2:
        hits.append("editorial decision thresholds")
    normalized = " ".join(text.casefold().split())
    if any(excerpt in normalized for excerpt in _REGISTERED_LAYER3_TEXTS):
        hits.append("registered Layer3 text")
    if hits:
        raise IsolationBreach(
            f"Three-layer isolation violation: Layer3 fingerprints {hits} detected about to enter {where}. "
            "A writer agent must not receive the pipeline's Layer3 material."
        )

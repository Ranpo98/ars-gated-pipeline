"""Safeguard #2: integrity gate (blocking gate at Stage 2.5 / 4.5).

Spec (from academic-pipeline/agents/integrity_verification_agent.md +
claim_verification_protocol.md + plagiarism_detection_protocol.md +
quality_rubrics.md). All deterministic formulas, unit-testable offline.

Final verdict (can be written directly as a function):
  PASS            ⟺ no SERIOUS, MEDIUM, MINOR, or claim problem of any kind
  PASS_WITH_NOTES ⟺ nothing blocking, but there are MINOR / MINOR_DISTORTION notes
  FAIL            ⟺ any SERIOUS / MEDIUM / MAJOR_DISTORTION / UNVERIFIABLE / UNVERIFIABLE_ACCESS
  Stage 4.5 must be PASS with zero issues (MINOR is re-checked too) to enter Stage 5
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Literal


class ClaimVerdict(str, Enum):
    VERIFIED = "VERIFIED"                       # None
    MINOR_DISTORTION = "MINOR_DISTORTION"       # counted as MINOR, blocks only at the final check
    MAJOR_DISTORTION = "MAJOR_DISTORTION"       # counted as SERIOUS, blocks
    UNVERIFIABLE = "UNVERIFIABLE"               # counted as SERIOUS, blocks
    UNVERIFIABLE_ACCESS = "UNVERIFIABLE_ACCESS" # counted as MEDIUM, blocks


@dataclass
class IntegrityInput:
    """Severity counts collected in each Phase."""

    serious: int = 0
    medium: int = 0
    minor: int = 0
    claim_verdicts: list[ClaimVerdict] = field(default_factory=list)


@dataclass
class IntegrityVerdict:
    verdict: Literal["PASS", "PASS_WITH_NOTES", "FAIL"]
    serious: int
    medium: int
    minor: int
    major_distortion: int
    unverifiable: int
    minor_distortion: int
    unverifiable_access: int
    reason: str


def integrity_verdict(
    data: IntegrityInput, *, stage: Literal["pre-review", "final-check"] = "pre-review"
) -> IntegrityVerdict:
    """The spec verdict formula. Stage 4.5 (final-check) needs zero issues (MINOR included) to pass."""
    cv = data.claim_verdicts
    major_distortion = cv.count(ClaimVerdict.MAJOR_DISTORTION)
    unverifiable = cv.count(ClaimVerdict.UNVERIFIABLE)
    minor_distortion = cv.count(ClaimVerdict.MINOR_DISTORTION)
    unv_access = cv.count(ClaimVerdict.UNVERIFIABLE_ACCESS)

    serious = data.serious + major_distortion + unverifiable
    medium = data.medium + unv_access
    minor = data.minor + minor_distortion

    blocking = serious > 0 or medium > 0
    has_notes = minor > 0

    if blocking:
        verdict = "FAIL"
        reason = f"Blocked: SERIOUS={serious} MEDIUM={medium} (both must be 0)"
    elif stage == "final-check" and has_notes:
        # Stage 4.5 iron rule: zero issues (MINOR is re-checked too) to enter Stage 5
        verdict = "FAIL"
        reason = f"Stage 4.5 requires zero issues; MINOR={minor} remains, refusing to enter Finalize"
    elif has_notes:
        verdict = "PASS_WITH_NOTES"
        reason = f"Passed (MINOR={minor} noted, not blocking)"
    else:
        verdict = "PASS"
        reason = "Passed: no SERIOUS/MEDIUM/MINOR"

    return IntegrityVerdict(
        verdict=verdict, serious=serious, medium=medium, minor=minor,
        major_distortion=major_distortion, unverifiable=unverifiable,
        minor_distortion=minor_distortion, unverifiable_access=unv_access,
        reason=reason,
    )


# Word overlap helper for a run of at least 20 identical words; not called by the pipeline.
VERBATIM_MIN_RUN = 20

_WORD_RE = re.compile(r"\w+")


def detect_verbatim(
    text: str, source: str, *, min_run: int = VERBATIM_MIN_RUN
) -> bool:
    """Whether there is a verbatim overlap of >= min_run consecutive identical words (longest common run of words)."""
    a = [w.lower() for w in _WORD_RE.findall(text)]
    b = [w.lower() for w in _WORD_RE.findall(source)]
    if len(a) < min_run or len(b) < min_run:
        return False
    # Classic longest-common-substring DP (word-level)
    best = 0
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        ai = a[i - 1]
        for j in range(1, len(b) + 1):
            if ai == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best >= min_run


# 5-dimension scoring rubric weights + editorial decision mapping
# Weights: Originality 20% / Methodology 25% / Evidence 25% / Coherence 15% / Writing 15%
RUBRIC_WEIGHTS = (0.20, 0.25, 0.25, 0.15, 0.15)
EditorialDecision = Literal["Accept", "Minor", "Major", "Reject"]
DECISION_THRESHOLDS: tuple[tuple[int, EditorialDecision], ...] = (
    (80, "Accept"), (65, "Minor"), (50, "Major"),
)


def weighted_rubric_score(
    originality: int,
    methodological_rigor: int,
    evidence_sufficiency: int,
    argument_coherence: int,
    writing_quality: int,
) -> float:
    """Final = O*.20 + M*.25 + E*.25 + C*.15 + W*.15 (0-100)."""
    vals = (
        originality,
        methodological_rigor,
        evidence_sufficiency,
        argument_coherence,
        writing_quality,
    )
    for v in vals:
        if not 0 <= v <= 100:
            raise ValueError(f"Dimension score must be within 0-100: {v}")
    return round(sum(v * w for v, w in zip(vals, RUBRIC_WEIGHTS)), 2)


def decision_from_score(score: float) -> EditorialDecision:
    """>=80 Accept / 65-79 Minor / 50-64 Major / <50 Reject."""
    for minimum, decision in DECISION_THRESHOLDS:
        if score >= minimum:
            return decision
    return "Reject"


def aggregate_severities(items: Iterable[str]) -> IntegrityInput:
    """Aggregate ['SERIOUS','MINOR',...] into an IntegrityInput (convenient for pipeline roll-ups)."""
    inp = IntegrityInput()
    for s in items:
        s = s.upper()
        if s in ("SERIOUS", "CRITICAL"):
            inp.serious += 1
        elif s == "MEDIUM":
            inp.medium += 1
        elif s == "MINOR":
            inp.minor += 1
    return inp

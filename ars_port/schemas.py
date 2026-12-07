"""Typed handoff schemas between pipeline stages.

Adapted from ARS shared/handoff_schemas.md. Numbers follow that file where a schema exists there;
2b is added here, and Schemas 9, 11 and 12 are not used. Agents that return structured output
use these models as their openai-agents `output_type`, so the SDK validates the returned structure.
"""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


def _drop_defaults(schema: dict) -> None:
    """Strict JSON schema makes every field required, so `default` must not appear."""
    for prop in schema.get("properties", {}).values():
        prop.pop("default", None)


class StrictModel(BaseModel):
    model_config = ConfigDict(json_schema_extra=_drop_defaults)


class Severity(str, Enum):
    NONE = "NONE"
    MINOR = "MINOR"
    MEDIUM = "MEDIUM"
    SERIOUS = "SERIOUS"
    CRITICAL = "CRITICAL"


# Schema 1: RQ Brief
class FINERScore(StrictModel):
    feasible: int = Field(ge=1, le=10)
    interesting: int = Field(ge=1, le=10)
    novel: int = Field(ge=1, le=10)
    ethical: int = Field(ge=1, le=10)
    relevant: int = Field(ge=1, le=10)


class RQBrief(StrictModel):
    research_question: str
    finer: FINERScore
    in_scope: list[str]
    out_of_scope: list[str]
    sub_questions: list[str] = Field(min_length=2, max_length=5)


# Schema 2: Bibliography
class Citation(StrictModel):
    key: str
    title: str
    authors: list[str]
    year: int | None = None
    doi: str | None = None
    venue: str | None = None
    evidence_level: str | None = None  # Level I..VII
    contamination_signal: bool = False


class Bibliography(StrictModel):
    citations: list[Citation]
    annotation_notes: str = ""


# Schema 2b: Methodology Plan
class MethodologyPlan(StrictModel):
    paradigm: str
    method: str
    data_strategy: str
    analytical_framework: str
    validity_criteria: list[str]
    alternatives: list[str]


# Schema 3: Synthesis
class Synthesis(StrictModel):
    themes: list[str] = Field(min_length=3, max_length=7)
    gap_analysis: str
    contradictions_resolved: list[str] = []


# Schema 4: Paper Draft
class PaperSection(StrictModel):
    name: str
    body: str  # markdown


class PaperDraft(StrictModel):
    title: str
    sections: list[PaperSection]  # a list: strict schema forbids free-form dict keys
    word_count: int = 0
    cited_keys: list[str] = []


def manuscript_text(draft: PaperDraft) -> str:
    """Plain Markdown rendering of a draft."""
    parts = [f"# {draft.title}"]
    parts += [f"## {section.name}\n\n{section.body}" for section in draft.sections]
    return "\n\n".join(parts)


class FormattedManuscript(StrictModel):
    title: str
    text: str
    cited_keys: list[str]


# Schema 5: Integrity Report
class IntegrityFinding(StrictModel):
    category: str  # citation / context / data / originality / claim
    severity: Severity
    detail: str
    locator: str = ""


class FailureModeEntry(StrictModel):
    mode: Literal["M1", "M2", "M3", "M4", "M5", "M6", "M7"]
    status: Literal["CLEAR", "SUSPECTED", "INSUFFICIENT_EVIDENCE"]  # OVERRIDDEN is user-only


class IntegrityReport(StrictModel):
    verdict: Literal["PASS", "PASS_WITH_NOTES", "FAIL"]
    findings: list[IntegrityFinding] = []
    failure_mode_log: list[FailureModeEntry] = []
    stage: Literal["pre-review", "final-check"] = "pre-review"


# Schema 6: Review Report
class DimensionScore(StrictModel):
    originality: int = Field(ge=0, le=100)
    methodological_rigor: int = Field(ge=0, le=100)
    evidence_sufficiency: int = Field(ge=0, le=100)
    argument_coherence: int = Field(ge=0, le=100)
    writing_quality: int = Field(ge=0, le=100)


class ReviewReport(StrictModel):
    reviewer_role: str
    scores: DimensionScore
    confidence: int = Field(ge=1, le=5)
    strengths: list[str] = []
    weaknesses: list[str] = []
    critical_issues: list[str] = []
    recommendation: Literal["Accept", "Minor", "Major", "Reject"]


# Schema 7: Revision Roadmap
class RoadmapItem(StrictModel):
    priority: Literal["P0", "P1", "P2"]
    issue: str
    suggested_action: str
    source_reviewer: str = ""


class RevisionRoadmap(StrictModel):
    items: list[RoadmapItem]
    decision: Literal["Accept", "Minor", "Major", "Reject"]


# Schema 8: Response to Reviewers
class ResponseToReviewers(StrictModel):
    responses: list[str]
    changes_made: list[str]


# Schema 10: Style Profile
class StyleProfile(StrictModel):
    avg_sentence_length: float = 0.0
    hedging_density: float = 0.0
    voice: Literal["active", "passive", "mixed"] = "mixed"
    notes: str = ""

"""Fault injection: the same pipeline and real SDK Runner, with scripted fake model output."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .fake_model import FakeModels
from .gates import REVIEWERS
from .mechanisms.citation_verification import levenshtein_similarity
from .pipeline import STAGE_INTEGRITY, STAGE_REVIEW, PipelineResult, ResearchPipeline
from .schemas import (
    Bibliography,
    Citation,
    DimensionScore,
    FailureModeEntry,
    IntegrityFinding,
    IntegrityReport,
    ReviewReport,
    Severity,
)

REAL_TITLE = "Attention Is All You Need"
CHANGED_TITLE = "Attention Is Not All You Need"
KNOWN_LIMIT = "passes: title similarity cannot detect a changed claim"


def citation(key: str, title: str, year: int) -> Citation:
    return Citation(key=key, title=title, authors=["Author"], year=year)


def failure_modes(**changed: str) -> list[FailureModeEntry]:
    return [FailureModeEntry(mode=f"M{i}", status=changed.get(f"M{i}", "CLEAR"))
            for i in range(1, 8)]


def review(score: int, recommendation: str) -> ReviewReport:
    return ReviewReport(
        reviewer_role="fake reviewer",
        scores=DimensionScore(originality=score, methodological_rigor=score,
                              evidence_sufficiency=score, argument_coherence=score,
                              writing_quality=score),
        confidence=4, recommendation=recommendation,
    )


FAIL_REPORT = IntegrityReport(
    verdict="FAIL", failure_mode_log=failure_modes(),
    findings=[IntegrityFinding(category="data", severity=Severity.SERIOUS,
                               detail="reported result has no source")],
)


@dataclass(frozen=True)
class Case:
    label: str
    overrides: dict[str, Any] = field(default_factory=dict)
    expected_stop: str = ""  # empty = must reach FINALIZE
    note: str = ""           # shown when the run has no stop reason


CASES = [
    Case("none (clean run)", note="all gates passed"),
    Case("fake citation",
         {"bibliography": Bibliography(citations=[
             citation("Vaswani2017", REAL_TITLE, 2017),
             citation("Fake2025", "Quantum Gradient Tunnels for Citation Synthesis", 2025),
         ])},
         STAGE_INTEGRITY),
    Case("FAIL integrity report", {"integrity_verification": FAIL_REPORT}, STAGE_INTEGRITY),
    Case("SUSPECTED failure mode",
         {"integrity_verification": IntegrityReport(
             verdict="PASS", failure_mode_log=failure_modes(M3="SUSPECTED"))},
         STAGE_INTEGRITY),
    Case("Reject-level scores", {r: review(5, "Reject") for r in REVIEWERS}, STAGE_REVIEW),
]
KNOWN_LIMIT_CASE = Case(
    "Known limit: changed claim",
    {"bibliography": Bibliography(citations=[citation("Vaswani2017", CHANGED_TITLE, 2017)])},
    note=f"title similarity {levenshtein_similarity(CHANGED_TITLE, REAL_TITLE):.3f}",
)


async def run_case(case: Case) -> PipelineResult:
    pipeline = ResearchPipeline("stress", model_for=FakeModels(case.overrides))
    return await pipeline.run_full("offline stress topic")


async def run_stress() -> int:
    """Print the table. Returns 0 only if every case ended where it should."""
    cases = [*CASES, KNOWN_LIMIT_CASE]
    results = [await run_case(case) for case in cases]
    as_expected = all(
        r.stopped_at == c.expected_stop and r.finalized == (not c.expected_stop)
        for c, r in zip(cases, results)
    )
    row = "{:<26}  {:<19}  {:<25}  {}"
    print("ARS-Port stress test: fake model output only, no live model run")
    print("Exit 0 = reached FINALIZE, exit 2 = stopped by a gate")
    print(f"All cases ended as expected: {'yes' if as_expected else 'NO'}\n")
    print(row.format("Injected fault", "Stopped at", "Reason", "Exit"))
    print(row.format("-" * 26, "-" * 19, "-" * 25, "----"))
    for case, result in zip(cases, results):
        print(row.format(case.label, result.stopped_at or "reached FINALIZE",
                         result.stop_reason or case.note, result.exit_code))
    print(f'  Title tested: "{CHANGED_TITLE}"')
    print(f"  {KNOWN_LIMIT}")
    return 0 if as_expected else 1

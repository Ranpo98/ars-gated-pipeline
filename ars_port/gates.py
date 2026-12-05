"""Connect agent outputs to the gates in mechanisms/."""
from __future__ import annotations

from .mechanisms.citation_verification import CitationVerifier, MatchStatus
from .mechanisms.failure_modes import FAILURE_MODES, FailureModeChecklist, ModeStatus
from .mechanisms.integrity_gate import (
    IntegrityInput,
    IntegrityVerdict,
    aggregate_severities,
    decision_from_score,
    weighted_rubric_score,
)
from .schemas import (
    Bibliography,
    DimensionScore,
    IntegrityFinding,
    IntegrityReport,
    PaperDraft,
    ReviewReport,
    RevisionRoadmap,
    Severity,
)

REVIEWERS = ("eic", "methodology_reviewer", "domain_reviewer",
             "perspective_reviewer", "devils_advocate_reviewer")

_CITATION_SEVERITY = {
    MatchStatus.S2_NOT_FOUND: Severity.SERIOUS,
    MatchStatus.DOI_MISMATCH: Severity.SERIOUS,
    MatchStatus.API_UNAVAILABLE: Severity.MEDIUM,
}
# Stop-message labels, so a lookup outage is not read as a fabricated source
_CITATION_LABELS = (
    (MatchStatus.API_UNAVAILABLE.value, "lookup unavailable"),
    (MatchStatus.S2_NOT_FOUND.value, "not found"),
    (MatchStatus.DOI_MISMATCH.value, "DOI mismatch"),
    ("draft cites a key missing", "key missing from bibliography"),
    ("bibliography is empty", "empty bibliography"),
)
_BLOCKING = (Severity.MEDIUM, Severity.SERIOUS, Severity.CRITICAL)
_MODE_RANK = {ModeStatus.CLEAR: 0, ModeStatus.INSUFFICIENT_EVIDENCE: 1, ModeStatus.SUSPECTED: 2}
_DECISION_RANK = {"Accept": 0, "Minor": 1, "Major": 2, "Reject": 3}


def _citation_finding(severity: Severity, detail: str, key: str) -> IntegrityFinding:
    return IntegrityFinding(category="citation", severity=severity, detail=detail, locator=key)


async def check_citations(
    bibliography: Bibliography, draft: PaperDraft, verifier: CitationVerifier
) -> list[IntegrityFinding]:
    """Check bibliography entries and cited keys."""
    findings: list[IntegrityFinding] = []
    if not bibliography.citations:
        findings.append(_citation_finding(Severity.SERIOUS, "bibliography is empty", ""))
    for citation in bibliography.citations:
        result = await verifier.verify(citation.title, year=citation.year)
        if result.status is not MatchStatus.S2_VERIFIED:
            findings.append(_citation_finding(
                _CITATION_SEVERITY[result.status],
                f"{result.status.value}: {citation.title}", citation.key,
            ))
    known_keys = {c.key for c in bibliography.citations}
    for key in draft.cited_keys:
        if key not in known_keys:
            findings.append(_citation_finding(
                Severity.SERIOUS, "draft cites a key missing from the bibliography", key,
            ))
    return findings


def integrity_input(
    report: IntegrityReport,
    citation_findings: list[IntegrityFinding],
    extra: IntegrityInput | None = None,
) -> IntegrityInput:
    """Combine report findings, citation findings and extra counts."""
    counts = aggregate_severities(f.severity.value for f in report.findings)
    if report.verdict == "FAIL" and not (counts.serious or counts.medium):
        counts.serious += 1
    if report.verdict == "PASS_WITH_NOTES" and not counts.minor:
        counts.minor += 1
    cited = aggregate_severities(f.severity.value for f in citation_findings)
    extra = extra or IntegrityInput()
    return IntegrityInput(
        serious=counts.serious + cited.serious + extra.serious,
        medium=counts.medium + cited.medium + extra.medium,
        minor=counts.minor + cited.minor + extra.minor,
        claim_verdicts=list(extra.claim_verdicts),
    )


def apply_failure_modes(
    checklist: FailureModeChecklist, report: IntegrityReport, *, stage: str
) -> None:
    """Copy M1-M7 from the report. Missing modes are INSUFFICIENT_EVIDENCE."""
    reported: dict[str, ModeStatus] = {}
    for entry in report.failure_mode_log:
        status = ModeStatus(entry.status)
        previous = reported.get(entry.mode, ModeStatus.CLEAR)
        reported[entry.mode] = max(status, previous, key=_MODE_RANK.__getitem__)
    for mode in FAILURE_MODES:
        checklist.set_status(
            mode, reported.get(mode, ModeStatus.INSUFFICIENT_EVIDENCE), stage=stage
        )


def stop_reason(
    report: IntegrityReport,
    citation_findings: list[IntegrityFinding],
    verdict: IntegrityVerdict,
    checklist: FailureModeChecklist,
    blockers: list[str],
) -> str:
    """Build the stop message."""
    reasons: list[str] = []
    if citation_findings:
        n = len(citation_findings)
        kinds: dict[str, int] = {}
        for f in citation_findings:
            label = next((text for prefix, text in _CITATION_LABELS
                          if f.detail.startswith(prefix)), "other")
            kinds[label] = kinds.get(label, 0) + 1
        detail = ", ".join(f"{k}: {v}" for k, v in kinds.items())
        reasons.append(f"{n} citation{'s' if n > 1 else ''} unverified ({detail})")
    if report.verdict == "FAIL" or any(f.severity in _BLOCKING for f in report.findings):
        reasons.append("integrity report FAIL")
    reasons += [f"mode {m} {checklist.statuses[m].value}" for m in blockers]
    return "; ".join(reasons) or verdict.reason


def editorial_decision(
    reports: dict[str, ReviewReport], roadmap: RevisionRoadmap
) -> tuple[dict[str, float], float, str]:
    """Compute weighted scores and take the strictest decision."""
    total_confidence = sum(r.confidence for r in reports.values())
    scores = {
        dimension: round(
            sum(getattr(r.scores, dimension) * r.confidence for r in reports.values())
            / total_confidence, 2)
        for dimension in DimensionScore.model_fields
    }
    final = weighted_rubric_score(**scores)
    votes = [decision_from_score(final), roadmap.decision,
             *(r.recommendation for r in reports.values())]
    decision = max(votes, key=_DECISION_RANK.__getitem__)
    if decision == "Accept" and reports["devils_advocate_reviewer"].critical_issues:
        decision = "Minor"
    return scores, final, decision

"""Gate regression tests: real SDK Runner + fake model output, no network."""
import asyncio
import socket

import pytest
from agents import AgentOutputSchema

from ars_port.agents import REGISTRY
from ars_port.cli import main
from ars_port.fake_model import FakeModels
from ars_port.gates import REVIEWERS
from ars_port.mechanisms.citation_verification import levenshtein_similarity
from ars_port.pipeline import (
    STAGE_FINAL,
    STAGE_INTEGRITY,
    STAGE_RE_REVIEW,
    STAGE_REVIEW,
    ResearchPipeline,
)
from ars_port.runner import stub_output
from ars_port.schemas import IntegrityFinding, IntegrityReport, RevisionRoadmap, Severity
from ars_port.state import StateError, StateTracker
from ars_port.stress import (
    CASES,
    CHANGED_TITLE,
    FAIL_REPORT,
    KNOWN_LIMIT,
    KNOWN_LIMIT_CASE,
    REAL_TITLE,
    failure_modes,
    review,
    run_case,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any non-loopback connection fails the test (asyncio on Windows uses loopback)."""
    real_connect = socket.socket.connect

    def guarded_connect(self, address):
        assert address[0] in ("127.0.0.1", "::1"), f"network call attempted: {address}"
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def run(overrides=None, **pipeline_kwargs):
    models = FakeModels(overrides)
    pipeline = ResearchPipeline("gate-test", model_for=models, **pipeline_kwargs)
    return asyncio.run(pipeline.run_full("gate test topic")), models


def report(verdict="PASS", findings=(), modes=None):
    return IntegrityReport(
        verdict=verdict, findings=list(findings),
        failure_mode_log=failure_modes() if modes is None else modes,
    )


def finding(severity):
    return IntegrityFinding(category="data", severity=severity, detail="injected")


def assert_stopped(result, stage):
    assert result.stopped_at == stage
    assert not result.finalized
    assert result.exit_code == 2
    assert "6-SUMMARY" in result.completed_stages


def case(label):
    return next(c for c in CASES if c.label == label)


# Strict schema + real Runner
def test_every_output_type_is_valid_strict_schema():
    def walk(node):
        if isinstance(node, dict):
            assert "default" not in node
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    output_types = {s.output_type for s in REGISTRY.values() if s.output_type}
    assert output_types
    for output_type in output_types:
        walk(AgentOutputSchema(output_type, strict_json_schema=True).json_schema())


def test_clean_run_reaches_finalize_through_sdk_runner():
    result, models = run()
    assert result.finalized and result.exit_code == 0 and result.stopped_at == ""
    assert result.final_decision == "Minor (weighted score 76.65)"
    # Fake models are reached only through Runner: each count proves a real SDK turn.
    assert models.calls["integrity_verification"] == 2
    assert models.calls["draft_writer"] == 2
    assert all(models.calls[r] == 2 for r in REVIEWERS)
    assert models.calls["formatter"] == 1


# One regression test per injected fault
def test_fake_citation_stops_at_integrity():
    result, models = run(case("fake citation").overrides)
    assert_stopped(result, STAGE_INTEGRITY)
    assert result.stop_reason.startswith("1 citation unverified (")
    assert "3-REVIEW" not in result.completed_stages
    assert models.calls["eic"] == 0


def test_fail_integrity_report_stops_at_integrity():
    result, _ = run(case("FAIL integrity report").overrides)
    assert_stopped(result, STAGE_INTEGRITY)
    assert result.stop_reason == "integrity report FAIL"


def test_suspected_failure_mode_stops_at_integrity():
    result, _ = run(case("SUSPECTED failure mode").overrides)
    assert_stopped(result, STAGE_INTEGRITY)
    assert result.stop_reason == "mode M3 SUSPECTED"


def test_reject_scores_stop_at_review_not_minor():
    result, models = run(case("Reject-level scores").overrides)
    assert_stopped(result, STAGE_REVIEW)
    assert result.final_decision == "Reject (weighted score 5.0)"
    assert models.calls["revision_coach"] == 0


def test_known_limit_changed_title_still_passes():
    assert round(levenshtein_similarity(CHANGED_TITLE, REAL_TITLE), 3) == 0.862
    result = asyncio.run(run_case(KNOWN_LIMIT_CASE))
    assert result.finalized and result.exit_code == 0


# Stage 4.5 checks the revised draft and a fresh report
def test_revised_draft_with_unknown_citation_stops_at_final_gate():
    revised = stub_output("draft_writer", "revision").model_copy(
        update={"cited_keys": ["Vaswani2017", "Invented2026"]})
    result, _ = run({"draft_writer#2": revised})
    assert_stopped(result, STAGE_FINAL)
    assert "2.5-INTEGRITY✓" in result.completed_stages
    assert result.stop_reason == "1 citation unverified (key missing from bibliography: 1)"


@pytest.mark.parametrize("final_report, reason", [
    (FAIL_REPORT, "integrity report FAIL"),
    (report(modes=failure_modes(M5="SUSPECTED")), "mode M5 SUSPECTED"),
])
def test_final_gate_reads_second_report(final_report, reason):
    result, _ = run({"integrity_verification#2": final_report})
    assert_stopped(result, STAGE_FINAL)
    assert result.stop_reason == reason


def test_final_gate_rejects_notes_only_report():
    result, _ = run({"integrity_verification#2": report(verdict="PASS_WITH_NOTES")})
    assert_stopped(result, STAGE_FINAL)


def test_finalize_requires_final_gate():
    with pytest.raises(StateError):
        StateTracker("t").transition("FINALIZE")


# Fail-closed details
@pytest.mark.parametrize("bad_report", [
    report(verdict="FAIL"),                                  # verdict with no findings
    report(findings=[finding(Severity.SERIOUS)]),            # PASS contradicted by a finding
    report(findings=[finding(Severity.CRITICAL)]),           # CRITICAL counts as blocking
    report(modes=[]),                                        # modes missing, not CLEAR
    report(modes=failure_modes(M1="INSUFFICIENT_EVIDENCE")),
    report(modes=[*failure_modes(M2="SUSPECTED"), *failure_modes()]),  # duplicate cannot clear
])
def test_integrity_gate_fails_closed(bad_report):
    result, _ = run({"integrity_verification": bad_report})
    assert_stopped(result, STAGE_INTEGRITY)


def test_unavailable_citation_lookup_blocks():
    result, _ = run(citation_lookup=lambda title: None)
    assert_stopped(result, STAGE_INTEGRITY)
    assert result.stop_reason == "1 citation unverified (lookup unavailable: 1)"


def test_one_reject_recommendation_cannot_pass_as_minor():
    result, _ = run({"methodology_reviewer": review(90, "Reject")})
    assert_stopped(result, STAGE_REVIEW)


def test_synthesizer_reject_is_respected():
    result, _ = run({"editorial_synthesizer": RevisionRoadmap(items=[], decision="Reject")})
    assert_stopped(result, STAGE_REVIEW)


def test_reject_after_revision_stops_at_re_review():
    result, _ = run({f"{r}#2": review(5, "Reject") for r in REVIEWERS})
    assert_stopped(result, STAGE_RE_REVIEW)
    assert "4-REVISE(loop1)" in result.completed_stages


def accept_overrides():
    return {**{r: review(90, "Accept") for r in REVIEWERS},
            "editorial_synthesizer": RevisionRoadmap(items=[], decision="Accept")}


def test_accept_skips_revision_but_not_final_gate():
    result, models = run(accept_overrides())
    assert result.finalized and models.calls["draft_writer"] == 1
    assert models.calls["integrity_verification"] == 2


def test_devils_advocate_critical_vetoes_accept():
    critical = review(90, "Accept").model_copy(update={"critical_issues": ["flaw"]})
    result, models = run({**accept_overrides(), "devils_advocate_reviewer": critical})
    assert result.final_decision.startswith("Minor")
    assert models.calls["draft_writer"] == 2


# CLI
def test_stress_command_output(capsys):
    assert main(["stress"]) == 0
    out = capsys.readouterr().out
    lines = out.strip().splitlines()
    assert len(lines) < 20
    assert lines[-1].strip() == KNOWN_LIMIT
    assert "no live model" in lines[0]
    assert ":\\" not in out and "/Users/" not in out


def test_retry_delay_follows_retry_after_then_backs_off():
    from ars_port.mechanisms.citation_verification import CitationVerifier
    assert CitationVerifier._retry_delay("7", 0) == 7.0
    assert CitationVerifier._retry_delay("999", 0) == 30.0
    assert [CitationVerifier._retry_delay(None, a) for a in range(5)] == [2.0, 4.0, 8.0, 16.0, 30.0]

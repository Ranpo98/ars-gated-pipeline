"""Pipeline integration tests (dry-run): stages, Layer3 fingerprints, and gate blocking."""
import asyncio

import pytest

from ars_port import context
from ars_port.context import IsolationBreach, assert_no_ground_truth, register_layer3_text
from ars_port.mechanisms.integrity_gate import IntegrityInput
from ars_port.pipeline import ResearchPipeline
from ars_port.state import StateError, StateTracker


def test_full_pipeline_dry_run_completes():
    pipe = ResearchPipeline("t1", dry_run=True)
    res = asyncio.run(pipe.run_full("transformer interpretability"))
    stages = res.completed_stages
    assert "1-RESEARCH" in stages
    assert "2-WRITE" in stages
    assert "2.5-INTEGRITY✓" in stages
    assert "3-REVIEW" in stages
    assert "5-FINALIZE" in stages
    assert "6-SUMMARY" in stages
    assert "PASS" in res.integrity_pre


def test_integrity_gate_blocks_review_when_serious():
    pipe = ResearchPipeline("t2", dry_run=True)
    res = asyncio.run(
        pipe.run_full("x", pre_integrity=IntegrityInput(serious=2))
    )
    # 2.5 FAIL → does not enter review, does not finalize
    assert "2.5-INTEGRITY✓" not in res.completed_stages
    assert "3-REVIEW" not in res.completed_stages
    assert "FAIL" in res.integrity_pre


def test_state_tracker_blocks_review_before_integrity():
    tr = StateTracker("t3")
    with pytest.raises(StateError):
        tr.transition("REVIEW")  # 2.5 not passed


@pytest.mark.parametrize("leak", [
    "O .20/M .25/E .25/C .15/W .15",
    "o \n.20 / m .25 / e .25 / c .15 / w .15",
    "O*.20 + M*.25 + E*.25 + C*.15 + W*.15",
    "o * 0.20 + m * .25",
    "(0.20, 0.25, 0.25, 0.15, 0.15)",
    "0.20, \n0.25, 0.25, 0.15, 0.15",
    ">=80 Accept/65-79 Minor",
    "50-64 Major / <50 Reject",
    ">= 80 accept and 65 - 79 minor",
    "RUBRIC_WEIGHTS",
    "rubric_ \nweights",
])
def test_pipeline_rubric_fingerprints_block(leak):
    with pytest.raises(IsolationBreach):
        assert_no_ground_truth(leak)


def test_research_evaluation_prose_does_not_block():
    assert_no_ground_truth("use a prespecified rubric to inspect blinded traces") is None
    assert_no_ground_truth("The ground truth labels are used in the analysis.") is None
    assert_no_ground_truth("A gold standard reference answer informs the scoring criteria.") is None
    assert_no_ground_truth(">=80 Accept") is None
    assert_no_ground_truth("O*.20") is None
    assert_no_ground_truth("Synthesis: theme A; Bibliography: ...") is None


def test_registered_layer3_text_blocks(monkeypatch):
    monkeypatch.setattr(context, "_REGISTERED_LAYER3_TEXTS", set())
    excerpt = "Private reviewer guidance requires a second independent scoring pass before release."
    register_layer3_text(excerpt)
    with pytest.raises(IsolationBreach):
        assert_no_ground_truth("Prefix\n" + excerpt.upper().replace(" ", "\n") + "\nSuffix")
    with pytest.raises(ValueError):
        register_layer3_text("rubric")


def test_stage2_isolation_breach_returns_stopped_result(monkeypatch):
    pipe = ResearchPipeline("stage2-breach", dry_run=True)
    original_run = pipe.runner.run

    async def run_with_leak(agent_key, input_text, *, context, is_writer=False):
        result = await original_run(agent_key, input_text, context=context, is_writer=is_writer)
        if agent_key == "research_architect":
            result.final_output.analytical_framework = "O .20/M .25/E .25/C .15/W .15"
        return result

    monkeypatch.setattr(pipe.runner, "run", run_with_leak)
    res = asyncio.run(pipe.run_full("leaderboard stability"))
    assert res.stopped_at == "Stage 2 WRITE"
    assert res.exit_code == 2
    assert "STOPPED at Stage 2 WRITE" in res.summary()
    assert res.completed_stages == ["1-RESEARCH", "6-SUMMARY"]
    assert res.logs[-1].stage == "Stage 2 WRITE"


def test_revision_isolation_breach_stops_before_re_review(monkeypatch):
    pipe = ResearchPipeline("revision-breach", dry_run=True)
    original_run = pipe.runner.run

    async def run_with_leak(agent_key, input_text, *, context, is_writer=False):
        result = await original_run(agent_key, input_text, context=context, is_writer=is_writer)
        if agent_key == "editorial_synthesizer":
            result.final_output.items[0].issue = "O .20/M .25/E .25/C .15/W .15"
        return result

    monkeypatch.setattr(pipe.runner, "run", run_with_leak)
    res = asyncio.run(pipe.run_full("leaderboard stability"))
    assert res.stopped_at == "Stage 4 REVISE"
    assert res.exit_code == 2
    assert "STOPPED at Stage 4 REVISE" in res.summary()
    assert "3-REVIEW" in res.completed_stages
    assert "4.5-FINAL-INTEGRITY✓" not in res.completed_stages
    assert "6-SUMMARY" in res.completed_stages
    assert res.logs[-1].stage == "Stage 4 REVISE"


def test_writer_and_reviewer_are_separate_calls():
    pipe = ResearchPipeline("t4", dry_run=True)
    asyncio.run(pipe.run_full("isolation test"))
    # The writer and reviewer are called separately (structural proof of isolation)
    assert pipe.ctx.writer_calls >= 1
    assert pipe.ctx.reviewer_calls >= 1


def test_final_integrity_zero_issue_rule_blocks_finalize():
    pipe = ResearchPipeline("t5", dry_run=True)
    res = asyncio.run(
        pipe.run_full("x", final_integrity=IntegrityInput(minor=1))
    )
    # 4.5 FAILs on even a single MINOR → does not finalize
    assert "5-FINALIZE" not in res.completed_stages
    assert "FAIL" in res.integrity_final

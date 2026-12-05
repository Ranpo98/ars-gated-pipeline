"""Pipeline integration tests (dry-run): all stages + three-layer isolation + gate blocking."""
import asyncio

import pytest

from ars_port.context import IsolationBreach, assert_no_ground_truth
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


def test_three_layer_isolation_hard_guard():
    # Writer input contains a Layer3 fingerprint → hard block
    with pytest.raises(IsolationBreach):
        assert_no_ground_truth("A rubric with scoring criteria and an expected score 80 got mixed in here")
    # Clean input passes
    assert_no_ground_truth("Synthesis: theme A; Bibliography: ...") is None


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

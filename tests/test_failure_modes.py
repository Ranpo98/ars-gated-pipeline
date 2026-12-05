"""Safeguard #2b, 7-mode failure checklist: M1-M7 state machine + block/override."""
import pytest

from ars_port.mechanisms.failure_modes import (
    FAILURE_MODES,
    FailureModeChecklist,
    ModeStatus,
)


def test_seven_modes_defined():
    assert sorted(FAILURE_MODES) == [f"M{i}" for i in range(1, 8)]


def test_all_clear_not_blocked():
    fm = FailureModeChecklist()
    assert fm.is_blocked(stage="pre-review") == (False, [])


def test_suspected_blocks_at_25():
    fm = FailureModeChecklist()
    fm.set_status("M2", ModeStatus.SUSPECTED, stage="pre-review")
    blocked, who = fm.is_blocked(stage="pre-review")
    assert blocked and who == ["M2"]


def test_insufficient_evidence_blocks_only_for_log_modes():
    fm = FailureModeChecklist()
    # M1 needs user logs → INSUFFICIENT also blocks
    fm.set_status("M1", ModeStatus.INSUFFICIENT_EVIDENCE, stage="pre-review")
    assert fm.is_blocked(stage="pre-review")[0] is True
    # M7 needs no logs → INSUFFICIENT warns and lets through
    fm2 = FailureModeChecklist()
    fm2.set_status("M7", ModeStatus.INSUFFICIENT_EVIDENCE, stage="pre-review")
    assert fm2.is_blocked(stage="pre-review")[0] is False


def test_override_requires_reasoning():
    fm = FailureModeChecklist()
    fm.set_status("M3", ModeStatus.SUSPECTED, stage="pre-review")
    with pytest.raises(ValueError):
        fm.override("M3", stage="pre-review", reasoning="   ")
    fm.override("M3", stage="pre-review", reasoning="data comes from real run #42")
    assert fm.is_blocked(stage="pre-review")[0] is False


def test_final_check_reblocks_unresolved_suspected():
    fm = FailureModeChecklist()
    fm.set_status("M5", ModeStatus.SUSPECTED, stage="pre-review")
    fm.set_status("M5", ModeStatus.SUSPECTED, stage="final-check")  # still unresolved
    assert fm.is_blocked(stage="final-check")[0] is True


def test_final_check_passes_when_resolved_to_clear():
    fm = FailureModeChecklist()
    fm.set_status("M5", ModeStatus.SUSPECTED, stage="pre-review")
    fm.set_status("M5", ModeStatus.CLEAR, stage="final-check")
    assert fm.is_blocked(stage="final-check")[0] is False


def test_audit_log_records_override_reasoning():
    fm = FailureModeChecklist()
    fm.set_status("M3", ModeStatus.SUSPECTED, stage="pre-review")
    fm.override("M3", stage="pre-review", reasoning="real run log #42")
    log = fm.audit_log()
    assert "M3" in log and "real run log #42" in log
    assert "M1" in log and "CLEAR (no flags)" in log

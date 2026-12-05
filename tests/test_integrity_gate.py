"""Safeguard #2, integrity gate: PASS/FAIL formula + plagiarism check + weighted scoring + decision mapping."""
import pytest

from ars_port.mechanisms.integrity_gate import (
    ClaimVerdict,
    IntegrityInput,
    decision_from_score,
    detect_verbatim,
    integrity_verdict,
    weighted_rubric_score,
)


def test_pass_when_all_zero():
    assert integrity_verdict(IntegrityInput()).verdict == "PASS"


def test_serious_blocks():
    assert integrity_verdict(IntegrityInput(serious=1)).verdict == "FAIL"


def test_medium_blocks():
    assert integrity_verdict(IntegrityInput(medium=1)).verdict == "FAIL"


def test_minor_is_pass_with_notes_pre_review():
    assert integrity_verdict(IntegrityInput(minor=1)).verdict == "PASS_WITH_NOTES"


def test_final_check_rejects_even_minor():
    # Stage 4.5 iron rule: pass only with zero issues (MINOR included)
    v = integrity_verdict(IntegrityInput(minor=1), stage="final-check")
    assert v.verdict == "FAIL"


def test_major_distortion_counts_as_serious():
    v = integrity_verdict(
        IntegrityInput(claim_verdicts=[ClaimVerdict.MAJOR_DISTORTION])
    )
    assert v.verdict == "FAIL" and v.serious == 1


def test_unverifiable_access_is_medium_blocks():
    v = integrity_verdict(
        IntegrityInput(claim_verdicts=[ClaimVerdict.UNVERIFIABLE_ACCESS])
    )
    assert v.verdict == "FAIL" and v.medium == 1


def test_verbatim_detects_20_word_run():
    src = " ".join(f"w{i}" for i in range(30))
    text = "intro " + src + " outro"
    assert detect_verbatim(text, src) is True


def test_verbatim_ignores_short_overlap():
    assert detect_verbatim("a b c d e", "a b c x y") is False


def test_weighted_rubric_formula():
    # 80*.2 + 70*.25 + 75*.25 + 85*.15 + 90*.15 = 78.5
    assert weighted_rubric_score(80, 70, 75, 85, 90) == 78.5


@pytest.mark.parametrize(
    "score,expected",
    [(80, "Accept"), (79, "Minor"), (65, "Minor"),
     (64, "Major"), (50, "Major"), (49, "Reject")],
)
def test_decision_thresholds(score, expected):
    assert decision_from_score(score) == expected


def test_rubric_rejects_out_of_range():
    with pytest.raises(ValueError):
        weighted_rubric_score(101, 0, 0, 0, 0)

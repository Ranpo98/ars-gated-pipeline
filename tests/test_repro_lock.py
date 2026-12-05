"""Safeguard #5, honest reproducibility record: repro_lock mandatory declaration + lint."""
from ars_port.mechanisms.repro_lock import (
    MANDATORY_DECLARATION,
    ReproLock,
    lint_repro_lock,
)


def _good_lock() -> dict:
    return ReproLock.build(
        model_id="gpt-5.5",
        skill_md_text="skill content",
        agents_bundle_text="agent|bundle",
        material_filenames=["a.md", "b.md"],
    ).to_dict()


def test_build_produces_valid_hashes_and_passes():
    res = lint_repro_lock(_good_lock())
    assert res.status == "pass"


def test_none_is_honest_opt_out():
    res = lint_repro_lock(None)
    assert res.status == "pass-with-warning"


def test_altered_declaration_is_fail():
    lock = _good_lock()
    lock["stochasticity_declaration"] = "a reworded declaration"
    assert lint_repro_lock(lock).status == "fail"


def test_mandatory_declaration_is_verbatim_default():
    assert ReproLock().stochasticity_declaration == MANDATORY_DECLARATION
    assert "not byte-reproducible" in MANDATORY_DECLARATION


def test_weight_stable_true_is_suspicious():
    lock = _good_lock()
    lock["model"]["weight_stable"] = True
    assert lint_repro_lock(lock).status == "fail"


def test_stub_hash_is_fail():
    lock = _good_lock()
    lock["prompts"]["skill_md_hash"] = ""
    assert lint_repro_lock(lock).status == "fail"


def test_unknown_schema_version_fail():
    lock = _good_lock()
    lock["schema_version"] = "9.9"
    assert lint_repro_lock(lock).status == "fail"

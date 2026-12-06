"""Safeguard #4, anti-sycophancy protocol: DA rebuttal scoring 1-5 + no consecutive concessions + score-trajectory regression."""
from ars_port.mechanisms.anti_sycophancy import (
    DevilsAdvocateLedger,
    RebuttalAction,
    early_stop_ok,
    score_regression,
)


def _ledger_one(sev="CRITICAL"):
    d = DevilsAdvocateLedger()
    d.add_finding("F1", sev, "x")
    return d


def test_score5_withdraws():
    d = _ledger_one()
    r = d.receive_rebuttal("F1", 5, addresses_core=True)
    assert r.action is RebuttalAction.WITHDRAW and d.findings["F1"].withdrawn


def test_score4_downgrades_severity():
    d = _ledger_one("CRITICAL")
    r = d.receive_rebuttal("F1", 4, addresses_core=True)
    assert r.action is RebuttalAction.DOWNGRADE
    assert d.findings["F1"].severity == "MAJOR"


def test_below_4_does_not_concede():
    d = _ledger_one("CRITICAL")
    r = d.receive_rebuttal("F1", 3, addresses_core=True)
    assert r.action is RebuttalAction.MAINTAIN
    assert d.findings["F1"].severity == "CRITICAL"


def test_no_consecutive_concession_raises_floor_to_5():
    d = DevilsAdvocateLedger()
    d.add_finding("F1", "CRITICAL", "a")
    d.add_finding("F2", "CRITICAL", "b")
    assert d.receive_rebuttal("F1", 4, addresses_core=True).action is RebuttalAction.DOWNGRADE
    # The last one was a concession → this score=4 is no longer a concession; downgraded to Maintain
    r2 = d.receive_rebuttal("F2", 4, addresses_core=True)
    assert r2.action is RebuttalAction.MAINTAIN
    assert d.findings["F2"].severity == "CRITICAL"


def test_deflection_not_scored():
    d = _ledger_one()
    r = d.receive_rebuttal("F1", 5, addresses_core=False)
    assert r.action is RebuttalAction.RESTATE
    assert not d.findings["F1"].withdrawn  # deflection does not count as a withdrawal


def test_persistence_is_not_valid_rebuttal():
    d = _ledger_one("MAJOR")
    for _ in range(4):
        r = d.receive_rebuttal("F1", 5, addresses_core=True, repeated_point=True)
    # After >=3 pushbacks on the same point the score no longer rises → Maintain; withdrawal not allowed
    assert r.action is RebuttalAction.MAINTAIN


def test_concession_rate_and_must_flag():
    d = DevilsAdvocateLedger()
    for i in range(4):
        d.add_finding(f"F{i}", "MAJOR", "x")
    d.receive_rebuttal("F0", 5, addresses_core=True)  # withdraw
    d.receive_rebuttal("F1", 1, addresses_core=True)  # strengthen
    d.receive_rebuttal("F2", 5, addresses_core=True)  # withdraw
    # 2/4 = 50%, not >50% → flag not forced
    assert d.concession_rate() == 0.5
    assert d.must_flag() is False


def test_sycophancy_health_levels():
    d = DevilsAdvocateLedger()
    for i in range(10):
        d.add_finding(f"F{i}", "MAJOR", "x")
    for i in range(7):  # 7/10 = 70% > 65%
        d.receive_rebuttal(f"F{i}", 5, addresses_core=True)
    assert d.sycophancy_health() == "HIGH"


def test_score_regression_levels():
    prev = {"originality": 80, "overall": 78}
    assert score_regression(prev, {"originality": 80, "overall": 78}).level == "NORMAL"
    assert score_regression(prev, {"originality": 78, "overall": 78}).level == "WARNING"
    assert score_regression(prev, {"originality": 70, "overall": 78}).level == "REGRESSION"


def test_early_stop():
    assert early_stop_ok(78, 80, has_p0=False) is True   # delta 2 < 3
    assert early_stop_ok(78, 82, has_p0=False) is False  # delta 4
    assert early_stop_ok(78, 79, has_p0=True) is False   # has P0

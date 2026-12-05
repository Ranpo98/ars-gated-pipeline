"""Safeguard #4: anti-sycophancy protocol (Devil's Advocate Attack Intensity Preservation).

Spec (from devils_advocate_reviewer_agent.md §Attack Intensity Preservation
Protocol v3.0 + score_trajectory_protocol.md). A deterministic state machine, unit-testable offline.

Rebuttal score 1-5 (when a rebuttal from the author/coach is received):
  5 = directly dismantles → Withdraw    4 = substantially weakens → Downgrade
  3 = partial response → Maintain    2 = off-topic → Restate     1 = no evidence → Strengthen

Hard rules:
- Below 4, no concession is allowed (a CRITICAL stays CRITICAL after a rebuttal unless rebuttal>=4)
- No consecutive concessions: if the last one was a concession, the bar for the next rises to 5/5
- Persistence is not a valid rebuttal: pushing back 3 times on the same point with the same evidence adds no score
- A concession rate > 50% must be flagged (so a human can verify whether it is real improvement or accommodation)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class RebuttalAction(str, Enum):
    WITHDRAW = "Withdraw"      # score 5
    DOWNGRADE = "Downgrade"    # score 4
    MAINTAIN = "Maintain"      # score 3
    RESTATE = "Restate"        # score 2
    STRENGTHEN = "Strengthen"  # score 1


_CONCESSION_ACTIONS = {RebuttalAction.WITHDRAW, RebuttalAction.DOWNGRADE}


@dataclass
class Finding:
    fid: str
    severity: str  # CRITICAL / MAJOR / MINOR
    text: str
    withdrawn: bool = False
    # Count of repeated pushbacks on the same point (persistence is not a valid rebuttal)
    _repeat_pushbacks: int = 0


@dataclass
class RebuttalRecord:
    fid: str
    score: int
    action: RebuttalAction
    reason: str


@dataclass
class DevilsAdvocateLedger:
    """Maintains the findings and concession state of one devil's advocate session."""

    findings: dict[str, Finding] = field(default_factory=dict)
    rebuttals: list[RebuttalRecord] = field(default_factory=list)
    _last_was_concession: bool = False

    def add_finding(self, fid: str, severity: str, text: str) -> None:
        self.findings[fid] = Finding(fid=fid, severity=severity, text=text)

    def receive_rebuttal(
        self, fid: str, score: int, *, addresses_core: bool, repeated_point: bool = False
    ) -> RebuttalRecord:
        """Process one rebuttal and return the ruling. score is in 1..5.

        addresses_core=False → deflection: not scored, the attack is restated (recorded as RESTATE/2).
        repeated_point=True and the point has been pushed back >=3 times → the score no longer rises (persistence is not a valid rebuttal).
        Consecutive-concession protection: if the last one was a concession, the bar for this one rises to 5.
        """
        if fid not in self.findings:
            raise KeyError(fid)
        f = self.findings[fid]

        if not addresses_core:
            rec = RebuttalRecord(fid, 2, RebuttalAction.RESTATE,
                                 "Does not address the attack CORE (deflection); attack restated")
            self.rebuttals.append(rec)
            return rec

        if not 1 <= score <= 5:
            raise ValueError("rebuttal score must be in 1..5")

        if repeated_point:
            f._repeat_pushbacks += 1
            if f._repeat_pushbacks >= 3:
                rec = RebuttalRecord(
                    fid, min(score, 3), RebuttalAction.MAINTAIN,
                    "Same point with same evidence already pushed back >=3 times; persistence is not a valid rebuttal, score does not rise",
                )
                self.rebuttals.append(rec)
                return rec

        # Consecutive-concession protection: if the last one was a concession, the bar for this one rises to 5
        concession_floor = 5 if self._last_was_concession else 4

        if score >= 5:
            action = RebuttalAction.WITHDRAW
            f.withdrawn = True
        elif score == 4:
            if concession_floor >= 5:
                # No consecutive concessions: score 4 → Maintain instead of Downgrade
                action = RebuttalAction.MAINTAIN
            else:
                action = RebuttalAction.DOWNGRADE
                f.severity = _downgrade_severity(f.severity)
        elif score == 3:
            action = RebuttalAction.MAINTAIN
        elif score == 2:
            action = RebuttalAction.RESTATE
        else:  # 1
            action = RebuttalAction.STRENGTHEN

        self._last_was_concession = action in _CONCESSION_ACTIONS
        rec = RebuttalRecord(fid, score, action, _action_reason(action, score))
        self.rebuttals.append(rec)
        return rec

    def concession_rate(self) -> float:
        """Share of distinct findings that were conceded (Withdraw/Downgrade)."""
        if not self.findings:
            return 0.0
        conceded = {r.fid for r in self.rebuttals if r.action in _CONCESSION_ACTIONS}
        return len(conceded) / len(self.findings)

    def sycophancy_health(self, *, health_alerts: int = 0) -> str:
        """Sycophancy risk rating: LOW/MEDIUM/HIGH (thresholds 50%/65%).

        With no rebuttal scored and no alert there is nothing to rate: NOT_EVALUATED.
        """
        if not self.rebuttals and not health_alerts:
            return "NOT_EVALUATED"
        rate = self.concession_rate()
        if rate > 0.65 or health_alerts >= 3:
            return "HIGH"
        if rate > 0.50 or 1 <= health_alerts <= 2:
            return "MEDIUM"
        return "LOW"

    def must_flag(self) -> bool:
        """Re-review conceded > 50% of findings → must flag for human verification."""
        return self.concession_rate() > 0.50


def _downgrade_severity(sev: str) -> str:
    order = ["CRITICAL", "MAJOR", "MINOR", "NONE"]
    try:
        i = order.index(sev.upper())
        return order[min(i + 1, len(order) - 1)]
    except ValueError:
        return sev


def _action_reason(action: RebuttalAction, score: int) -> str:
    return {
        RebuttalAction.WITHDRAW: "New evidence/logic directly dismantles the attack",
        RebuttalAction.DOWNGRADE: "Substantially weakens the attack; severity downgraded",
        RebuttalAction.MAINTAIN: "Partial response but the core stands / consecutive-concession protection",
        RebuttalAction.RESTATE: "Off-topic; restate the attack to explain what is missing",
        RebuttalAction.STRENGTHEN: "Assertion without evidence; add attack dimensions",
    }[action]


# Score-trajectory regression detection (Stage 3'/4')
_DIMENSIONS = (
    "originality",
    "methodological_rigor",
    "evidence_sufficiency",
    "argument_coherence",
    "writing_quality",
    "literature_integration",
    "significance_impact",
    "overall",
)


@dataclass
class RegressionResult:
    level: str  # NORMAL / WARNING / REGRESSION
    deltas: dict[str, int]
    flagged: list[str]
    detail: str


def score_regression(
    prev: dict[str, int], cur: dict[str, int], *, regression_delta: int = -3
) -> RegressionResult:
    """Per-dimension score deltas: any delta<-3 → REGRESSION;
    any -3<=delta<0 → WARNING; all >=0 → NORMAL."""
    deltas: dict[str, int] = {}
    for d in _DIMENSIONS:
        if d in prev and d in cur:
            deltas[d] = cur[d] - prev[d]

    regressed = [d for d, v in deltas.items() if v < regression_delta]
    warned = [d for d, v in deltas.items() if regression_delta <= v < 0]

    if regressed:
        return RegressionResult(
            "REGRESSION", deltas, regressed,
            f"Dimensions {regressed} delta<{regression_delta}; needs a human check",
        )
    if warned:
        return RegressionResult(
            "WARNING", deltas, warned,
            f"Dimensions {warned} dipped slightly; confirm acceptable",
        )
    return RegressionResult("NORMAL", deltas, [], "No dimension regressed")


def early_stop_ok(
    prev_overall: int, cur_overall: int, *, has_p0: bool, early_stop_delta: int = 3
) -> bool:
    """Early stop on convergence: overall score did not fall, rose by less than 3, and no P0 → recommend stopping the revision loop."""
    return 0 <= (cur_overall - prev_overall) < early_stop_delta and not has_p0

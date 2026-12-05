"""Safeguard #3: 7-mode AI research failure checklist (M1-M7).

Blocks at Stage 2.5 and 4.5; Stage 6 only reports.

State machine: each mode is in {CLEAR, SUSPECTED, INSUFFICIENT_EVIDENCE}
Blocking condition (Stage 2.5):
  block ⟺ (any == SUSPECTED) ∨ (Mode∈{1,3,5,6} and == INSUFFICIENT_EVIDENCE)
  INSUFFICIENT_EVIDENCE for Mode∈{2,4,7} → warn and let through; re-checked at 4.5
Stage 4.5: any mode that was SUSPECTED at 2.5 must be resolved to CLEAR or user-OVERRIDDEN-with-reasoning;
          otherwise it blocks again and Finalize is refused.
The checklist supports an override with a reason. The pipeline has no override command.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ModeStatus(str, Enum):
    CLEAR = "CLEAR"
    SUSPECTED = "SUSPECTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    OVERRIDDEN = "OVERRIDDEN"  # produced only by a user override with reasoning


@dataclass(frozen=True)
class FailureMode:
    code: str
    name: str
    meaning: str
    # Modes that can be ruled out only with user logs (their INSUFFICIENT_EVIDENCE also blocks)
    needs_user_logs: bool


FAILURE_MODES: dict[str, FailureMode] = {
    "M1": FailureMode("M1", "Implementation bug passes AI self-review", "The code has a bug that the AI cannot detect on its own", True),
    "M2": FailureMode("M2", "Hallucinated citations", "Fabricates references that do not exist", False),
    "M3": FailureMode("M3", "Hallucinated experimental results", "Fabricates data", True),
    "M4": FailureMode("M4", "Shortcut-taking", "Exploits spurious correlations in the data", False),
    "M5": FailureMode("M5", "Bug presented as a new finding", "Repackages an error", True),
    "M6": FailureMode("M6", "Methodological fabrication", "Invents research methods", True),
    "M7": FailureMode("M7", "Framing lock-in", "Locks in the approach at an early stage and cannot change it later", False),
}


@dataclass
class OverrideRecord:
    mode: str
    stage: str
    reasoning: str  # The user's own words, permanently kept in the process record


@dataclass
class FailureModeChecklist:
    """Tracks each mode's status and history across Stage 2.5 / 4.5."""

    statuses: dict[str, ModeStatus] = field(
        default_factory=lambda: {m: ModeStatus.CLEAR for m in FAILURE_MODES}
    )
    history: dict[str, list[str]] = field(
        default_factory=lambda: {m: [] for m in FAILURE_MODES}
    )
    overrides: list[OverrideRecord] = field(default_factory=list)

    def set_status(self, mode: str, status: ModeStatus, *, stage: str) -> None:
        if mode not in FAILURE_MODES:
            raise KeyError(mode)
        self.statuses[mode] = status
        self.history[mode].append(f"{stage}:{status.value}")

    def override(self, mode: str, *, stage: str, reasoning: str) -> None:
        """User override. Must carry reasoning (no escape hatch: empty reasoning is rejected)."""
        if not reasoning.strip():
            raise ValueError("Override must provide reasoning; there is no --no-block escape hatch")
        self.statuses[mode] = ModeStatus.OVERRIDDEN
        self.history[mode].append(f"{stage}:OVERRIDDEN")
        self.overrides.append(OverrideRecord(mode, stage, reasoning.strip()))

    def is_blocked(self, *, stage: str) -> tuple[bool, list[str]]:
        """Return (whether blocked, list of modes that triggered the block)."""
        blockers: list[str] = []
        for code, st in self.statuses.items():
            if st == ModeStatus.SUSPECTED:
                blockers.append(code)
            elif st == ModeStatus.INSUFFICIENT_EVIDENCE:
                if FAILURE_MODES[code].needs_user_logs:
                    blockers.append(code)
                # Otherwise (M2/M4/M7): warn and let through; re-checked at 4.5
        if stage == "final-check":
            # Stage 4.5: was ever SUSPECTED and is still not CLEAR/OVERRIDDEN → block again
            for code, hist in self.history.items():
                ever_suspected = any("SUSPECTED" in h for h in hist)
                resolved = self.statuses[code] in (
                    ModeStatus.CLEAR,
                    ModeStatus.OVERRIDDEN,
                )
                if ever_suspected and not resolved and code not in blockers:
                    blockers.append(code)
        return (len(blockers) > 0, sorted(set(blockers)))

    def audit_log(self) -> str:
        """Stage 6 Failure Mode Audit Log. One line per mode; flagged modes are expanded."""
        lines = ["# Failure Mode Audit Log"]
        for code, fm in FAILURE_MODES.items():
            st = self.statuses[code]
            if st == ModeStatus.CLEAR and not any(
                "SUSPECTED" in h for h in self.history[code]
            ):
                lines.append(f"- {code} {fm.name}: CLEAR (no flags)")
            else:
                lines.append(
                    f"- {code} {fm.name}: final state={st.value} | history={self.history[code]}"
                )
                for ov in self.overrides:
                    if ov.mode == code:
                        lines.append(
                            f"    OVERRIDE@{ov.stage} user reasoning: {ov.reasoning!r}"
                        )
        return "\n".join(lines)

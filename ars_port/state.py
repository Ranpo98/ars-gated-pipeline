"""StateTracker: the single source of truth for pipeline state.

Corresponds to ARS's state_tracker_agent: the only state writer, version numbers increase monotonically
and are never reused, and entry into review is blocked when the integrity report is missing.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


class StateError(RuntimeError):
    """Illegal state transition/write."""


@dataclass
class PipelineState:
    paper_id: str
    stage: str = "INIT"
    version: int = 0
    materials: dict[str, Any] = field(default_factory=dict)
    revision_loops: int = 0
    integrity_verified: bool = False
    integrity_timestamp: str = ""
    final_integrity_verified: bool = False
    history: list[str] = field(default_factory=list)

    def _log(self, msg: str) -> None:
        self.history.append(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}")


class StateTracker:
    """Every state change must go through here. Simulates ARS write access control."""

    def __init__(self, paper_id: str):
        self.state = PipelineState(paper_id=paper_id)
        self.state._log(f"StateTracker initialised for paper {paper_id}")

    def set_material(self, key: str, value: Any) -> None:
        self.state.materials[key] = value
        self.state.version += 1  # monotonically increasing, never reused
        self.state._log(f"material[{key}] set (v{self.state.version})")

    def get_material(self, key: str, default: Any = None) -> Any:
        return self.state.materials.get(key, default)

    def transition(self, to_stage: str) -> None:
        # Iron rule: REVIEW cannot be entered unless the integrity gate has passed
        if to_stage == "REVIEW" and not self.state.integrity_verified:
            raise StateError(
                "BLOCKED: cannot enter Stage 3 REVIEW because the Stage 2.5 integrity gate has not passed. "
                "(ARS iron rule: Stage 2.5 cannot be skipped even on mid-entry)"
            )
        if to_stage == "FINALIZE" and not self.state.final_integrity_verified:
            raise StateError("BLOCKED: cannot enter FINALIZE because Stage 4.5 has not passed.")
        self.state._log(f"transition {self.state.stage} -> {to_stage}")
        self.state.stage = to_stage

    def mark_integrity(self, verified: bool) -> None:
        self.state.integrity_verified = verified
        self.state.integrity_timestamp = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.state._log(f"integrity_verified={verified}")

    def mark_final_integrity(self, verified: bool) -> None:
        self.state.final_integrity_verified = verified
        self.state._log(f"final_integrity_verified={verified}")

    def bump_revision_loop(self) -> int:
        self.state.revision_loops += 1
        self.state._log(f"revision_loop -> {self.state.revision_loops}")
        return self.state.revision_loops

    def dashboard(self) -> str:
        s = self.state
        return (
            f"paper_id={s.paper_id} stage={s.stage} v{s.version} "
            f"integrity={'✓' if s.integrity_verified else '✗'} "
            f"revisions={s.revision_loops} materials={list(s.materials)}"
        )

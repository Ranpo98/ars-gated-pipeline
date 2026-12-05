"""Pipeline orchestration team (5 agents). Corresponds to ARS academic-pipeline/agents/.

The orchestrator does no substantive work: it detects the stage / recommends the mode / dispatches / transitions / tracks / checkpoints.
"""
from __future__ import annotations

from ..mechanisms.failure_modes import FAILURE_MODES
from ..schemas import IntegrityReport
from ._base import AgentSpec, spec

# The verifier needs the mode definitions, not only the codes, to judge each mode.
_MODE_DEFINITIONS = "; ".join(
    f"{m.code} {m.name} ({m.meaning})" for m in FAILURE_MODES.values()
)

PIPELINE: dict[str, AgentSpec] = {
    "pipeline_orchestrator": spec(
        "pipeline_orchestrator", "Pipeline-Orchestrator", "main orchestrator",
        "Detect which stage the pipeline is in, recommend the mode, dispatch sub-teams, and manage stage transitions and "
        "checkpoints. **Do no substantive scholarly work.** Before a FULL checkpoint, ask yourself 5 "
        "self-checks (citation integrity / sycophantic concessions / quality trajectory / scope discipline / integrity).",
    ),
    "state_tracker": spec(
        "state_tracker", "State-Tracker", "state tracking",
        "The only state writer; records stage / materials / revision loops; version numbers increase monotonically and are never reused; "
        "material gap detection; a missing integrity report forces a block on entering review.",
    ),
    "integrity_verification": spec(
        "integrity_verification", "Integrity-Verifier", "integrity verification",
        "The 100% citation/data verification blocking gate for Stage 2.5 / 4.5. A: citation existence (three states: "
        "VERIFIED/NOT_FOUND/MISMATCH, no gray zone), B: citation context, C: data cross-checking, "
        "D: plagiarism check (VERBATIM = a run of >=20 identical words with no quote marks), E: claim veracity "
        "(VERIFIED/MINOR_DISTORTION/MAJOR_DISTORTION/UNVERIFIABLE/"
        "UNVERIFIABLE_ACCESS). Also run the 7-mode failure checklist: " + _MODE_DEFINITIONS + ". "
        "Give each mode CLEAR, SUSPECTED or INSUFFICIENT_EVIDENCE. "
        "Verdict: any of SERIOUS/MEDIUM/MAJOR_DISTORTION/UNVERIFIABLE > 0 → FAIL; "
        "Stage 4.5 requires zero issues (MINOR included). Never output \"partially verified\".",
        output_type=IntegrityReport,
        temperature=0.1,
    ),
    "collaboration_depth": spec(
        "collaboration_depth", "Collaboration-Observer", "collaboration depth observer",
        "Assess the user-AI collaboration pattern (Delegation Intensity / Cognitive Vigilance / "
        "Cognitive Reallocation, each 0-10, + Zone 1/2/3). **Advisory only; never blocks.** "
        "Must enumerate at least 2 places where the collaboration could have gone deeper; use purely descriptive language.",
    ),
    "claim_ref_alignment_audit": spec(
        "claim_ref_alignment_audit", "Claim-Audit", "claim alignment audit",
        "Sample-audit claim↔reference alignment + negative-constraint "
        "compliance, and emit claim_drift / uncited_assertions / constraint_violations; "
        "HIGH-WARN → triggers formatter REFUSE. Gate between Stage 4 and 5.",
        temperature=0.1,
    ),
}

"""Five rule modules with offline tests. Pipeline enforcement varies by module."""

from .anti_sycophancy import (
    DevilsAdvocateLedger,
    RebuttalAction,
    score_regression,
)
from .citation_verification import (
    CitationVerifier,
    S2Result,
    levenshtein_similarity,
    normalize_title,
)
from .failure_modes import (
    FAILURE_MODES,
    FailureModeChecklist,
    ModeStatus,
)
from .integrity_gate import (
    ClaimVerdict,
    integrity_verdict,
    weighted_rubric_score,
    decision_from_score,
)
from .repro_lock import (
    MANDATORY_DECLARATION,
    ReproLock,
    lint_repro_lock,
)

__all__ = [
    "CitationVerifier",
    "S2Result",
    "levenshtein_similarity",
    "normalize_title",
    "integrity_verdict",
    "weighted_rubric_score",
    "decision_from_score",
    "ClaimVerdict",
    "FAILURE_MODES",
    "FailureModeChecklist",
    "ModeStatus",
    "DevilsAdvocateLedger",
    "RebuttalAction",
    "score_regression",
    "ReproLock",
    "lint_repro_lock",
    "MANDATORY_DECLARATION",
]

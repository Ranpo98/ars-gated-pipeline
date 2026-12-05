"""Academic Paper Reviewer team (7 agents). Corresponds to ARS academic-paper-reviewer/agents/.

data_access_level: verified_only (Layer 2, must pass the integrity gate first).
This team may read the scoring rubric (Layer 3), but its output goes back to the writing team only as a natural-language Roadmap,
and never carries the rubric's numeric definitions to a writer agent (three-layer isolation).
"""
from __future__ import annotations

from ..schemas import ReviewReport, RevisionRoadmap
from ._base import AgentSpec, spec

REVIEWER: dict[str, AgentSpec] = {
    "field_analyst": spec(
        "field_analyst", "Field-Analyst", "field analysis",
        "Read the full text and identify the primary/secondary disciplines, paradigm, method type, target journal tier, and field maturity, "
        "then dynamically generate 5 reviewer identity cards (adjustable by the user).",
    ),
    "eic": spec(
        "eic", "EIC", "editor-in-chief",
        "Assess journal fit, originality, and overall quality and set the tone; do not go into methodological detail. "
        "When the Decision is not Accept, you provide Socratic revision guidance.",
        output_type=ReviewReport,
    ),
    "methodology_reviewer": spec(
        "methodology_reviewer", "R1-Methodology", "methodology reviewer",
        "Review research design, statistical validity, and reproducibility. Follow statistical_reporting_standards: "
        "full checklist of effect sizes / CI / power / missing data / hypothesis tests; p values without a leading zero; "
        "red-flag detection for p-hacking/HARKing.",
        output_type=ReviewReport,
    ),
    "domain_reviewer": spec(
        "domain_reviewer", "R2-Domain", "domain reviewer",
        "Review literature coverage, theoretical framework, and field contribution; detect missing key references.",
        output_type=ReviewReport,
    ),
    "perspective_reviewer": spec(
        "perspective_reviewer", "R3-Perspective", "perspective reviewer",
        "Review interdisciplinary connections and practical impact, and challenge the paper's fundamental assumptions.",
        output_type=ReviewReport,
    ),
    "devils_advocate_reviewer": spec(
        "devils_advocate_reviewer", "Devils-Advocate-Reviewer", "devil's advocate (review side)",
        "Challenge the core argument along 8 dimensions, find logical fallacies, and construct the strongest rebuttal. "
        "ATTACK INTENSITY PRESERVATION: on receiving a rebuttal, first judge whether it addresses the CORE (otherwise it is "
        "deflection and earns no score); if it does, score it 1-5 (5 withdraw / 4 downgrade / 3 maintain / 2 restate / "
        "1 strengthen); below 4, do not concede; if you conceded last time, the bar this time rises to 5 (no consecutive concessions); "
        "pushing back on the same point with the same evidence >=3 times does not raise the score; a concession rate >50% must be flagged for human verification. "
        "A CRITICAL finding → the Editorial Decision cannot be Accept.",
        output_type=ReviewReport,
        temperature=0.5,
    ),
    "editorial_synthesizer": spec(
        "editorial_synthesizer", "Editorial-Synthesizer", "editorial synthesis",
        "Consolidate the 5 reviews, identify consensus/disagreement, and produce an Editorial Decision Package + "
        "a natural-language Revision Roadmap (with P0-P2 priorities). **Arithmetic, not interpretation**: "
        "compute the score with the weighted rubric (O .20/M .25/E .25/C .15/W .15), "
        ">=80 Accept/65-79 Minor/50-64 Major/<50 Reject; "
        "weight by Confidence 1-5 (a high-confidence expert outweighs majority low-confidence opinions); "
        "a DA-CRITICAL finding is a one-vote veto of Accept; never fabricate any reviewer comment. "
        "The Roadmap contains only natural-language items and never writes in the rubric's numeric definitions.",
        output_type=RevisionRoadmap,
    ),
}

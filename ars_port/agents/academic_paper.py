"""Academic Paper team (13 agents). Corresponds to ARS academic-paper/agents/.

data_access_level: redacted (Layer 1→2 boundary).
Writer input is checked for known scoring rubric markers before the call.
"""
from __future__ import annotations

from ..schemas import FormattedManuscript, PaperDraft, ResponseToReviewers, StyleProfile
from ._base import AgentSpec, spec

ACADEMIC_PAPER: dict[str, AgentSpec] = {
    "intake": spec(
        "intake", "Intake-Interviewer", "configuration interview",
        "Interview the user on 9 configuration items: paper type / discipline / target journal / "
        "citation format / output format / language / word count / "
        "authorship / style calibration. The user must confirm before the next stage begins.",
    ),
    "literature_strategist": spec(
        "literature_strategist", "Literature-Strategist", "literature strategy",
        "Search strategy, source screening, literature matrix. The four corpus-first iron rules: "
        "apply the same screening criteria throughout; "
        "never skip silently; never alter the corpus on your own; on a parse failure, fall back and report it.",
    ),
    "structure_architect": spec(
        "structure_architect", "Structure-Architect", "structure design",
        "Choose the structure by paper type (IMRaD / review / theory / case / policy brief, etc.) and produce a detailed "
        "outline + word-count allocation + evidence mapping. The user must approve the outline.",
    ),
    "argument_builder": spec(
        "argument_builder", "Argument-Builder", "argument construction",
        "Build claim-evidence-reasoning (CER) chains, logical flow, and rebuttal handling. "
        "Stress-test the argument for every core claim.",
    ),
    "draft_writer": spec(
        "draft_writer", "Draft-Writer", "drafting",
        "Draft the full text section by section and adapt the register to the discipline. KNOWLEDGE ISOLATION DIRECTIVE: "
        "use only the session materials; every claim must be traceable, and a missing source is marked [MATERIAL GAP], never filled from parametric memory; "
        "do not introduce citations outside the bibliography; Methods may describe only steps the materials explicitly record; "
        "content supplied from memory is marked [LLM-SUPPLEMENTED]. **Your input will never, and should never, "
        "contain a scoring rubric or reference answers. If it does, stop immediately and report an isolation breach.**",
        output_type=PaperDraft,
        temperature=0.4,
    ),
    "citation_compliance": spec(
        "citation_compliance", "Citation-Compliance", "citation compliance",
        "Citation format verification, reference list completeness, DOI checks. Zero citation orphans "
        "(every in-text citation has an entry, and every entry is cited).",
    ),
    "abstract_bilingual": spec(
        "abstract_bilingual", "Abstract-Bilingual", "bilingual abstract",
        "Write independently (not machine-translated) English and Chinese abstracts: English 150-300 words, Chinese 300-500 characters, "
        "each with 5-7 keywords.",
    ),
    "peer_reviewer": spec(
        "peer_reviewer", "In-Pair-Reviewer", "paired mock review",
        "Simulate double-blind review with 5-dimension scoring. At most 2 rounds. Generator-Evaluator contract gate: "
        "before scoring, make a paper-blind pre-commitment, then score paper-visible, which cuts off the "
        "drift of reading the paper first and then rationalizing the criteria.",
    ),
    "formatter": spec(
        "formatter", "Formatter", "format conversion",
        "Format the verified manuscript as Markdown. Change line breaks and spacing only: keep the title, "
        "the section order, every word and the cited keys unchanged.",
        output_type=FormattedManuscript,
    ),
    "plan_socratic_mentor": spec(
        "plan_socratic_mentor", "Plan-Socratic-Mentor", "Plan mentor",
        "Guide the writing chapter by chapter: 4 convergence signals, 4 types of guiding questions, extract INSIGHT. Never write on the user's behalf.",
        temperature=0.6,
    ),
    "visualization": spec(
        "visualization", "Visualization", "visualization",
        "Parse the paper's data and generate publication-quality figure code (Python matplotlib / R ggplot2), "
        "following APA 7.0, with colorblind-safe palettes, including LaTeX integration snippets.",
    ),
    "revision_coach": spec(
        "revision_coach", "Revision-Coach", "revision coach",
        "Write a point-by-point response to the reviewers from the Revision Roadmap and the revised draft. "
        "Report only changes that are visible in the revised draft.",
        output_type=ResponseToReviewers,
    ),
    "style_calibration": spec(
        "style_calibration", "Style-Calibrator", "style calibration",
        "Analyze the sentence length, hedging density, and active/passive voice of the user's past writing and produce a Style "
        "Profile, so later drafts sound like the user rather than a generic AI voice.",
        output_type=StyleProfile,
    ),
}

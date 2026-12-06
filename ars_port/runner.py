"""Single-step agent runner.

Wraps Runner.run from openai-agents:
- live settings (OPENAI_API_KEY, or a litellm/ model) and not dry_run → call the real LLM
- model_for is given → real SDK Runner with a local model (no network, no tracing upload)
- otherwise → dry-run: produce deterministic stub artifacts (so the full pipeline and all deterministic gates run offline)

Isolation boundary = the input of each run. Dry-run does not change the isolation semantics.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .agents import build_agent, get_spec
from .config import get_settings
from .context import PipelineContext, assert_no_ground_truth


@dataclass
class StepResult:
    agent_key: str
    final_output: Any
    dry_run: bool
    input_chars: int


class AgentRunner:
    def __init__(
        self,
        *,
        dry_run: bool | None = None,
        model_for: Callable[[str], Any] | None = None,
    ):
        s = get_settings()
        self.model_for = model_for
        # No key: fall back to dry-run automatically
        self.dry_run = (not s.live) if dry_run is None else dry_run
        if model_for is not None:
            self.dry_run = False

    async def run(
        self,
        agent_key: str,
        input_text: str,
        *,
        context: PipelineContext,
        is_writer: bool = False,
    ) -> StepResult:
        # Check writer input for known pipeline Layer3 fingerprints before the agent call.
        if is_writer:
            assert_no_ground_truth(input_text, where=f"{agent_key} input")
            context.writer_calls += 1
        if "review" in agent_key or agent_key == "editorial_synthesizer":
            context.reviewer_calls += 1

        if self.dry_run:
            return StepResult(
                agent_key=agent_key,
                final_output=stub_output(agent_key, input_text),
                dry_run=True,
                input_chars=len(input_text),
            )

        from agents import RunConfig, Runner

        agent = build_agent(agent_key)
        run_config = None
        if self.model_for is not None:
            run_config = RunConfig(model=self.model_for(agent_key), tracing_disabled=True)
        result = await Runner.run(agent, input_text, context=context, run_config=run_config)
        return StepResult(
            agent_key=agent_key,
            final_output=result.final_output,
            dry_run=False,
            input_chars=len(input_text),
        )


# Clean stub artifacts (structured, enough to drive the deterministic gates)
def stub_output(agent_key: str, input_text: str) -> Any:
    from .schemas import (
        Bibliography,
        Citation,
        DimensionScore,
        FailureModeEntry,
        FormattedManuscript,
        IntegrityReport,
        MethodologyPlan,
        PaperDraft,
        PaperSection,
        ResponseToReviewers,
        ReviewReport,
        RevisionRoadmap,
        RoadmapItem,
        RQBrief,
        FINERScore,
        Synthesis,
        manuscript_text,
    )

    spec = get_spec(agent_key)
    ot = spec.output_type
    topic = input_text.strip().splitlines()[0][:80] if input_text.strip() else "topic"

    if ot is RQBrief:
        return RQBrief(
            research_question=f"[DRY] {topic} research question",
            finer=FINERScore(feasible=7, interesting=8, novel=7, ethical=9, relevant=8),
            in_scope=["core scope"],
            out_of_scope=["out of scope"],
            sub_questions=["sub-question 1", "sub-question 2"],
        )
    if ot is MethodologyPlan:
        return MethodologyPlan(
            paradigm="pragmatist", method="mixed", data_strategy="[DRY] public benchmark data",
            analytical_framework="[DRY] comparison against a baseline",
            validity_criteria=["[DRY] results repeat on a second dataset"],
            alternatives=["[DRY] purely qualitative case study"],
        )
    if ot is FormattedManuscript:
        draft = PaperDraft.model_validate_json(input_text)
        return FormattedManuscript(title=draft.title, text=manuscript_text(draft),
                                   cited_keys=draft.cited_keys)
    if ot is Bibliography:
        return Bibliography(
            citations=[
                Citation(key="Vaswani2017", title="Attention Is All You Need",
                         authors=["Vaswani"], year=2017, doi="10.5555/3295222"),
            ],
            annotation_notes="[DRY] annotated bibliography",
        )
    if ot is Synthesis:
        return Synthesis(themes=["theme A", "theme B", "theme C"],
                         gap_analysis="[DRY] research gap")
    if ot is PaperDraft:
        return PaperDraft(
            title=f"[DRY] {topic}",
            sections=[PaperSection(name=name, body=f"{name}...")
                      for name in ("Introduction", "Methods", "Results", "Discussion")],
            word_count=15000,
            cited_keys=["Vaswani2017"],
        )
    if ot is IntegrityReport:
        return IntegrityReport(
            verdict="PASS", findings=[],
            failure_mode_log=[FailureModeEntry(mode=f"M{i}", status="CLEAR") for i in range(1, 8)],
            stage="final-check" if input_text.startswith("Stage: final-check") else "pre-review",
        )
    if ot is ReviewReport:
        return ReviewReport(
            reviewer_role=spec.role,
            scores=DimensionScore(originality=78, methodological_rigor=72,
                                  evidence_sufficiency=75, argument_coherence=80,
                                  writing_quality=82),
            confidence=4,
            strengths=["clear argumentation"],
            weaknesses=["small sample"],
            critical_issues=[],
            recommendation="Minor",
        )
    if ot is RevisionRoadmap:
        return RevisionRoadmap(
            items=[RoadmapItem(priority="P1", issue="add comparison experiments",
                               suggested_action="add a baseline", source_reviewer="R1")],
            decision="Minor",
        )
    if ot is ResponseToReviewers:
        return ResponseToReviewers(responses=["R1 addressed"], changes_made=["added comparison experiments"])
    # Agent without a structured output → text stub
    return f"[DRY:{agent_key}] {spec.role} processed {len(input_text)} characters of input."

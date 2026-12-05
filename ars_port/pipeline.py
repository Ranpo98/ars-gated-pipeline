"""Academic research pipeline (orchestrated in code).

Design basis (findings from researching openai-agents): a deterministic flow with 30+ agents and
multiple gates should be driven by Python control flow, with the SDK only executing single steps.
One independent Runner.run per agent step gives separate call contexts. Mandatory gates are blocking
function calls, not prompt suggestions.

Stage methods, in order:
      1 RESEARCH → 2 WRITE → 2.5 INTEGRITY (must pass) → 3 REVIEW
      → up to 2 rounds of 4 REVISE and 3' RE-REVIEW
      → 4.5 FINAL INTEGRITY (zero issues) → 5 FINALIZE → 6 PROCESS SUMMARY
Every gate reads agent outputs through gates.py. A blocked run records where it stopped and
why, skips the remaining stages, and still writes the Stage 6 summary.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .agents import prompt_bundle
from .agents._base import PHILOSOPHY
from .context import IsolationBreach, PipelineContext
from .gates import (
    REVIEWERS,
    apply_failure_modes,
    check_citations,
    editorial_decision,
    integrity_input,
    stop_reason,
)
from .formatting import formatting_problems
from .mechanisms.anti_sycophancy import (
    DevilsAdvocateLedger,
    early_stop_ok,
    score_regression,
)
from .mechanisms.citation_verification import CitationVerifier
from .mechanisms.failure_modes import FailureModeChecklist
from .mechanisms.integrity_gate import IntegrityInput, integrity_verdict
from .mechanisms.repro_lock import ReproLock, lint_repro_lock
from .offline_citations import offline_lookup
from .config import get_settings
from .runner import AgentRunner
from .state import StateError, StateTracker

STAGE_WRITE = "Stage 2 WRITE"
STAGE_INTEGRITY = "Stage 2.5 INTEGRITY"
STAGE_REVIEW = "Stage 3 REVIEW"
STAGE_RE_REVIEW = "Stage 3' RE-REVIEW"
STAGE_REVISE = "Stage 4 REVISE"
STAGE_FINAL = "Stage 4.5 FINAL"
STAGE_FINALIZE = "Stage 5 FINALIZE"


@dataclass
class StageLog:
    stage: str
    note: str


@dataclass
class PipelineResult:
    paper_id: str
    topic: str
    completed_stages: list[str] = field(default_factory=list)
    logs: list[StageLog] = field(default_factory=list)
    final_decision: str = ""
    stopped_at: str = ""   # empty unless a gate or isolation check stopped the run
    stop_reason: str = ""
    integrity_pre: str = ""
    integrity_final: str = ""
    sycophancy_health: str = ""
    failure_audit: str = ""
    repro_lock_lint: str = ""
    dashboard: str = ""
    artifacts: dict[str, Any] = field(default_factory=dict)

    @property
    def finalized(self) -> bool:
        return "5-FINALIZE" in self.completed_stages

    @property
    def exit_code(self) -> int:
        return 0 if self.finalized else 2

    def summary(self) -> str:
        outcome = (f"STOPPED at {self.stopped_at}: {self.stop_reason}"
                   if self.stopped_at else "reached FINALIZE")
        lines = [
            f"- ARS-Port pipeline result · {self.paper_id} -",
            f"Topic: {self.topic}",
            f"Outcome: {outcome}",
            f"Completed stages: {' → '.join(self.completed_stages)}",
            f"Stage 2.5 integrity gate: {self.integrity_pre}",
            f"Stage 4.5 final integrity: {self.integrity_final}",
            f"Editorial decision: {self.final_decision}",
            f"Sycophancy risk rating: {self.sycophancy_health}",
            f"repro_lock lint: {self.repro_lock_lint}",
            f"State: {self.dashboard}",
            "",
            self.failure_audit,
        ]
        return "\n".join(lines)


class ResearchPipeline:
    def __init__(
        self,
        paper_id: str,
        *,
        dry_run: bool | None = None,
        model_for: Callable[[str], Any] | None = None,
        citation_lookup: Callable[[str], list[dict] | None] | None = None,
    ):
        self.paper_id = paper_id
        self.tracker = StateTracker(paper_id)
        s = get_settings()
        self.runner = AgentRunner(dry_run=dry_run, model_for=model_for)
        if citation_lookup is None and (self.runner.dry_run or model_for is not None):
            citation_lookup = offline_lookup  # offline runs never touch the network
        self.ctx = PipelineContext(
            paper_id=paper_id,
            tracker=self.tracker,
            s2_client=CitationVerifier(
                api_key=s.s2_api_key, base_url=s.s2_base_url, lookup=citation_lookup
            ),
        )
        self.prompt_texts = (PHILOSOPHY, prompt_bundle())  # captured before any agent runs
        self.fm = FailureModeChecklist()
        self.da = DevilsAdvocateLedger()
        self.result = PipelineResult(paper_id=paper_id, topic="")

    def _log(self, stage: str, note: str) -> None:
        self.result.logs.append(StageLog(stage, note))

    def _stop(self, stage: str, reason: str) -> None:
        self.result.stopped_at = stage
        self.result.stop_reason = reason

    async def _step(self, key: str, text: str, *, is_writer: bool = False):
        return await self.runner.run(key, text, context=self.ctx, is_writer=is_writer)

    # Stage 1 RESEARCH
    async def stage1_research(self, topic: str) -> None:
        self.tracker.transition("RESEARCH")
        rq = (await self._step("research_question", topic)).final_output
        plan = (await self._step("research_architect", str(rq))).final_output
        bib = (await self._step("bibliography", f"{rq}\n\nMethodology plan: {plan}")).final_output
        syn = (await self._step("synthesis", f"{bib}\n\nMethodology plan: {plan}")).final_output
        self.tracker.set_material("rq_brief", rq)
        self.tracker.set_material("methodology_plan", plan)
        self.tracker.set_material("bibliography", bib)
        self.tracker.set_material("synthesis", syn)
        self.result.artifacts.update(rq_brief=rq, methodology_plan=plan, bibliography=bib, synthesis=syn)
        self.result.completed_stages.append("1-RESEARCH")

    # Stage 2 WRITE (writer agent: the hard isolation line applies)
    async def stage2_write(self) -> None:
        self.tracker.transition("WRITE")
        syn = self.tracker.get_material("synthesis")
        bib = self.tracker.get_material("bibliography")
        # Research prose may discuss evaluation; the runner checks for pipeline Layer3 fingerprints.
        plan = self.tracker.get_material("methodology_plan")
        write_input = f"Topic material:\nMethodology plan: {plan}\nSynthesis: {syn}\nBibliography: {bib}"
        try:
            draft = (await self._step("draft_writer", write_input, is_writer=True)).final_output
        except IsolationBreach as exc:
            self._log(STAGE_WRITE, f"FAIL: {exc}")
            self._stop(STAGE_WRITE, str(exc))
            return
        self.tracker.set_material("draft", draft)
        self.result.artifacts["draft"] = draft
        self.result.completed_stages.append("2-WRITE")

    # Shared integrity gate: re-reads the current draft and bibliography every time
    async def _integrity_gate(self, stage: str, extra: IntegrityInput | None) -> tuple[bool, str]:
        draft = self.tracker.get_material("draft")
        bibliography = self.tracker.get_material("bibliography")
        report = (await self._step(
            "integrity_verification",
            f"Stage: {stage}\nDraft: {draft}\nBibliography: {bibliography}",
        )).final_output
        citation_findings = await check_citations(bibliography, draft, self.ctx.s2_client)
        apply_failure_modes(self.fm, report, stage=stage)

        verdict = integrity_verdict(integrity_input(report, citation_findings, extra), stage=stage)
        blocked, blockers = self.fm.is_blocked(stage=stage)
        ok = verdict.verdict != "FAIL" and not blocked
        summary = f"{verdict.verdict} ({verdict.reason})"
        if blocked:
            summary += f" | failure mode blocked: {blockers}"
        if not ok:
            label = STAGE_INTEGRITY if stage == "pre-review" else STAGE_FINAL
            self._log(label, f"FAIL: {summary}")
            self._stop(label, stop_reason(report, citation_findings, verdict, self.fm, blockers))
        return ok, summary

    # Stage 2.5 INTEGRITY (MANDATORY, deterministic gate)
    async def stage25_integrity(self, extra: IntegrityInput | None = None) -> bool:
        self._log("2.5", "Run integrity verification + citation check + 7-mode failure checklist")
        ok, self.result.integrity_pre = await self._integrity_gate("pre-review", extra)
        self.tracker.mark_integrity(ok)
        if ok:
            self.result.completed_stages.append("2.5-INTEGRITY✓")
        return ok

    # Stage 3 REVIEW / 3' RE-REVIEW (reviewers run separately from the writer)
    async def stage3_review(self, *, re_review: bool = False) -> str:
        self.tracker.transition("REVIEW")  # raises StateError here if 2.5 has not passed
        review_input = f"Manuscript to review:\n{self.tracker.get_material('draft')}"
        if re_review:
            response = self.tracker.get_material("response_to_reviewers")
            review_input += f"\n\nAuthor response to the previous review:\n{response}"
        reports = {}
        for reviewer in REVIEWERS:
            reports[reviewer] = (await self._step(reviewer, review_input)).final_output
        reviews = "\n".join(f"{key}: {report}" for key, report in reports.items())
        roadmap = (await self._step("editorial_synthesizer", f"5 reviews:\n{reviews}")).final_output
        for i, issue in enumerate(reports["devils_advocate_reviewer"].critical_issues, 1):
            self.da.add_finding(f"DA{i}", "CRITICAL", issue)

        scores, final, decision = editorial_decision(reports, roadmap)
        self.result.final_decision = f"{decision} (weighted score {final})"
        current = {**{k: int(v) for k, v in scores.items()}, "overall": int(final)}
        loops = self.tracker.state.revision_loops
        if re_review:
            change = score_regression(self.tracker.get_material("review_scores", {}), current)
            self._log("3'", f"Score change after loop {loops}: {change.level} - {change.detail}")
            self.result.artifacts.setdefault("score_changes", []).append(
                {"loop": loops, "level": change.level, "detail": change.detail})
        self.tracker.set_material("roadmap", roadmap)
        self.tracker.set_material("review_scores", current)
        self.result.artifacts["roadmap"] = roadmap
        out_of_loops = loops >= get_settings().max_revision_loops
        if decision == "Reject" or (re_review and decision == "Major" and out_of_loops):
            self._stop(STAGE_RE_REVIEW if re_review else STAGE_REVIEW,
                       f"{decision} (score {final})")
        else:
            self.result.completed_stages.append(f"3'-RE-REVIEW(loop{loops})" if re_review else "3-REVIEW")
        return decision

    # Stage 4 REVISE (one round; the cap is also enforced here)
    async def stage4_revise(self) -> None:
        limit = get_settings().max_revision_loops
        if self.tracker.state.revision_loops >= limit:
            raise StateError(f"BLOCKED: the revision cap of {limit} loops has been reached.")
        loop = self.tracker.bump_revision_loop()
        self.tracker.transition("REVISE")
        roadmap = self.tracker.get_material("roadmap")
        draft = self.tracker.get_material("draft")
        # Revision is a writing action, so its input has the same Layer3 check.
        try:
            revised = (await self._step(
                "draft_writer",
                f"Revise according to the Revision Roadmap:\n{roadmap}\n\nCurrent draft:\n{draft}",
                is_writer=True,
            )).final_output
        except IsolationBreach as exc:
            self._log(STAGE_REVISE, f"FAIL: {exc}")
            self._stop(STAGE_REVISE, str(exc))
            return
        response = (await self._step(
            "revision_coach", f"Revision Roadmap:\n{roadmap}\n\nRevised draft:\n{revised}"
        )).final_output
        self.tracker.set_material("draft", revised)
        self.tracker.set_material("response_to_reviewers", response)
        self.result.artifacts["draft"] = revised
        self.result.artifacts.setdefault("responses_to_reviewers", []).append(response)
        self.result.completed_stages.append(f"4-REVISE(loop{loop})")

    async def _revise_until_settled(self, decision: str) -> None:
        """Revise and re-review until accepted, converged, stopped or out of loops."""
        limit = get_settings().max_revision_loops
        while decision in ("Minor", "Major"):
            before = self.tracker.get_material("review_scores", {}).get("overall", 0)
            await self.stage4_revise()
            if self.result.stopped_at:
                return
            decision = await self.stage3_review(re_review=True)
            if self.result.stopped_at or decision == "Accept":
                return
            if self.tracker.state.revision_loops >= limit:
                self._log("4", f"Revision cap of {limit} reached with decision {decision}")
                return
            after = self.tracker.get_material("review_scores", {}).get("overall", 0)
            has_p0 = any(i.priority == "P0" for i in self.tracker.get_material("roadmap").items)
            if decision == "Minor" and early_stop_ok(before, after, has_p0=has_p0):
                self._log("4", "Early stop on convergence: score did not fall, rose by less than 3, and no P0")
                return

    # Stage 4.5 FINAL INTEGRITY (MANDATORY, zero issues, on the current draft)
    async def stage45_final_integrity(self, extra: IntegrityInput | None = None) -> bool:
        self._log("4.5", "Final integrity verification (FRESH, as if 2.5 never happened; must have zero issues)")
        ok, self.result.integrity_final = await self._integrity_gate("final-check", extra)
        self.tracker.mark_final_integrity(ok)
        if ok:
            self.result.completed_stages.append("4.5-FINAL-INTEGRITY✓")
        return ok

    # Stage 5 FINALIZE
    async def stage5_finalize(self) -> None:
        self.tracker.transition("FINALIZE")
        draft = self.tracker.get_material("draft")
        formatted = (await self._step("formatter", draft.model_dump_json())).final_output
        problems = formatting_problems(draft, formatted)
        if problems:
            self._log("5", f"FAIL: {'; '.join(problems)}")
            self._stop(STAGE_FINALIZE, "; ".join(problems))
            return
        self.tracker.set_material("final_manuscript", formatted)
        self.result.artifacts["final_manuscript"] = formatted
        self.result.completed_stages.append("5-FINALIZE")

    # Stage 6 PROCESS SUMMARY
    def stage6_summary(self) -> None:
        self.result.sycophancy_health = self.da.sycophancy_health()
        self.result.failure_audit = self.fm.audit_log()
        scripted = self.runner.dry_run or self.runner.model_for is not None
        skill_text, agents_text = self.prompt_texts
        lock = ReproLock.build(
            model_id="scripted-offline" if scripted else get_settings().model,
            skill_md_text=skill_text,
            agents_bundle_text=agents_text,
            material_filenames=list(self.tracker.state.materials),
        )
        self.result.repro_lock_lint = "; ".join(
            lint_repro_lock(lock.to_dict()).messages
        )
        self.result.artifacts["repro_lock"] = lock.to_dict()
        self.result.dashboard = self.tracker.dashboard()
        self.result.completed_stages.append("6-SUMMARY")

    # Full pipeline
    async def _run_gated_stages(
        self, pre_integrity: IntegrityInput | None, final_integrity: IntegrityInput | None
    ) -> bool:
        if not await self.stage25_integrity(pre_integrity):
            return False  # Blocked by the gate: do not enter review
        await self._revise_until_settled(await self.stage3_review())
        if self.result.stopped_at:
            return False
        return await self.stage45_final_integrity(final_integrity)

    async def run_full(
        self,
        topic: str,
        *,
        pre_integrity: IntegrityInput | None = None,
        final_integrity: IntegrityInput | None = None,
    ) -> PipelineResult:
        self.result.topic = topic
        await self.stage1_research(topic)
        await self.stage2_write()
        if not self.result.stopped_at and await self._run_gated_stages(pre_integrity, final_integrity):
            await self.stage5_finalize()
        self.stage6_summary()
        return self.result

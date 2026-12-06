"""Command-line entry point.

  python -m ars_port.cli agents              list the agent registry (38 agents, 4 teams)
  python -m ars_port.cli plan "<topic>"      run the full staged pipeline
  python -m ars_port.cli lit-review "<topic>"  Stage 1 only (literature research)
  python -m ars_port.cli verify "<title>"    test the citation verification mechanism
  python -m ars_port.cli demo                offline demo of the 5 safeguards against common failures
  python -m ars_port.cli stress              fault injection through the gates (fake model output)

Without OPENAI_API_KEY and without a litellm/ model, the CLI falls back to dry-run: the LLM stages produce stub
artifacts, and the gates that the pipeline enforces run on them.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from .agents import agent_count, list_agents
from .config import get_settings


def _cmd_agents() -> None:
    teams = list_agents()
    print(f"ARS-Port agent registry ({agent_count()} agents, 4 teams)\n")
    titles = {
        "deep_research": "Deep Research (research team)",
        "academic_paper": "Academic Paper (writing team)",
        "reviewer": "Academic Paper Reviewer (review team)",
        "pipeline": "Academic Pipeline (orchestration team)",
    }
    for team, keys in teams.items():
        print(f"■ {titles.get(team, team)}: {len(keys)} agents")
        for k in keys:
            print(f"    · {k}")
        print()


async def _cmd_plan(topic: str, *, lit_only: bool = False) -> int:
    from .pipeline import ResearchPipeline

    s = get_settings()
    mode = f"real LLM ({s.model})" if s.live else "DRY-RUN (no model key; stub artifacts, the safeguards are still exercised)"
    print(f"Run mode: {mode}\nTopic: {topic}\n{'-' * 50}")
    pipe = ResearchPipeline(paper_id="cli-paper")
    if lit_only:
        await pipe.stage1_research(topic)
        print("Stage 1 complete. Artifact keys:", list(pipe.result.artifacts))
        print("State:", pipe.tracker.dashboard())
        return 0
    res = await pipe.run_full(topic)
    print(res.summary())
    if not s.live:
        print("Note: this was a dry run on stub artifacts; no model output was checked.")
    return res.exit_code


async def _cmd_verify(title: str) -> None:
    from .mechanisms.citation_verification import CitationVerifier

    s = get_settings()
    v = CitationVerifier(api_key=s.s2_api_key, base_url=s.s2_base_url)
    print(f"Verifying: {title!r}")
    r = await v.verify(title)
    print(f"  status={r.status.value}  sim={r.similarity:.3f}")
    print(f"  matched={r.matched_title!r} ({r.matched_year})")
    print(f"  {r.detail}")


def _cmd_demo() -> None:
    """Offline demo of the 5 safeguards; no API key needed."""
    from .mechanisms.anti_sycophancy import DevilsAdvocateLedger
    from .mechanisms.citation_verification import levenshtein_similarity
    from .mechanisms.failure_modes import FailureModeChecklist, ModeStatus
    from .mechanisms.integrity_gate import (
        IntegrityInput,
        ClaimVerdict,
        decision_from_score,
        integrity_verdict,
        weighted_rubric_score,
    )
    from .mechanisms.repro_lock import ReproLock, lint_repro_lock

    print("- ARS-Port: 5 safeguards against common failures · offline demo -\n")

    print("① Citation verification (Levenshtein threshold 0.70)")
    a, b = "Attention Is All You Need", "attention is all you need!"
    c = "A Completely Different Paper Title"
    print(f"  sim({a!r}, after normalization) = {levenshtein_similarity(a, b):.3f} → accepted")
    print(f"  sim(vs unrelated title) = {levenshtein_similarity(a, c):.3f} → rejected\n")

    print("② Integrity gate (deterministic PASS/FAIL formula)")
    v1 = integrity_verdict(IntegrityInput(serious=1))
    v2 = integrity_verdict(
        IntegrityInput(claim_verdicts=[ClaimVerdict.MINOR_DISTORTION]),
        stage="final-check",
    )
    print(f"  SERIOUS=1 → {v1.verdict} ({v1.reason})")
    print(f"  Stage4.5 with only 1 MINOR → {v2.verdict} ({v2.reason})\n")

    print("③ Anti-sycophancy protocol (consecutive concessions raise the bar to 5)")
    da = DevilsAdvocateLedger()
    da.add_finding("F1", "CRITICAL", "methodological flaw")
    da.add_finding("F2", "CRITICAL", "insufficient evidence")
    r1 = da.receive_rebuttal("F1", 4, addresses_core=True)
    r2 = da.receive_rebuttal("F2", 4, addresses_core=True)
    print(f"  first score=4 → {r1.action.value} (CRITICAL→{da.findings['F1'].severity})")
    print(f"  consecutive score=4 → {r2.action.value} (blocked: consecutive concessions are not allowed)\n")

    print("④ 7-mode failure checklist (M1-M7 state machine)")
    fm = FailureModeChecklist()
    fm.set_status("M3", ModeStatus.SUSPECTED, stage="pre-review")
    blocked, who = fm.is_blocked(stage="pre-review")
    print(f"  M3 (hallucinated experimental results)=SUSPECTED → Stage2.5 blocked={blocked} {who}")
    fm.override("M3", stage="pre-review", reasoning="data comes from real run log #42")
    print(f"  user override with reasoning → blocked={fm.is_blocked(stage='pre-review')[0]}\n")

    print("⑤ Honest reproducibility record (repro_lock + mandatory-declaration lint)")
    lock = ReproLock.build(model_id="gpt-5.5", skill_md_text="x",
                           agents_bundle_text="y", material_filenames=["a.md"])
    good = lint_repro_lock(lock.to_dict())
    bad = lock.to_dict()
    bad["stochasticity_declaration"] = "a reworded declaration"
    print(f"  compliant lock → {good.status}")
    print(f"  declaration reworded → {lint_repro_lock(bad).status} (warning sign)\n")

    print("Weighted score mapping:")
    sc = weighted_rubric_score(82, 80, 81, 84, 85)
    print(f"  weighted={sc} → decision={decision_from_score(sc)} (≥80 Accept)")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="ars", description="ARS-Port academic research pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("agents", help="list the agent registry")
    sp = sub.add_parser("plan", help="run the full staged pipeline")
    sp.add_argument("topic")
    sl = sub.add_parser("lit-review", help="Stage 1 only (literature research)")
    sl.add_argument("topic")
    sv = sub.add_parser("verify", help="test citation verification")
    sv.add_argument("title")
    sub.add_parser("demo", help="offline demo of the 5 safeguards against common failures")
    sub.add_parser("stress", help="run fault injection through the gates (fake model output)")
    args = p.parse_args(argv)
    if args.cmd == "agents":
        _cmd_agents()
    elif args.cmd == "plan":
        return asyncio.run(_cmd_plan(args.topic))
    elif args.cmd == "lit-review":
        asyncio.run(_cmd_plan(args.topic, lit_only=True))
    elif args.cmd == "verify":
        asyncio.run(_cmd_verify(args.title))
    elif args.cmd == "demo":
        _cmd_demo()
    elif args.cmd == "stress":
        from .stress import run_stress

        return asyncio.run(run_stress())
    return 0


if __name__ == "__main__":
    sys.exit(main())

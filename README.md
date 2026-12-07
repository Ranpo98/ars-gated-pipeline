# Academic research pipeline sample

This repository (ARS-Port in the code) ports Cheng-I Wu's Academic Research Skills, a Claude Code skill pack, into a Python research pipeline built with openai-agents-python. It does not need the original runtime. Python fixes the order of work and computes gate decisions from structured reports and citation results. The rules are deterministic and can be tested offline. They still depend on the quality of agent reports and citation lookup results.

## How a full run works

The registry holds 38 roles. A full run calls only the roles in this path. Each named role runs in a separate SDK `Runner.run` call.

```text
topic
  -> research_question -> research_architect -> bibliography -> synthesis
  -> draft_writer
  -> Stage 2.5 integrity_verification -> citation check -> failure modes -> integrity verdict
  -> five reviewers -> editorial_synthesizer -> editorial decision
  -> zero to two rounds of draft_writer -> revision_coach -> five reviewers -> editorial_synthesizer
  -> Stage 4.5 fresh integrity_verification -> citation check -> failure modes -> zero issue verdict
  -> formatter -> Python text check
  -> Stage 6 summary and reproducibility record
```

The five reviewers are the editor in chief, methodology reviewer, domain reviewer, perspective reviewer, and devil's advocate reviewer. Python takes the strictest of their recommendations, the weighted score decision, and the editorial roadmap. A normal gate failure stops the remaining stages and produces a Stage 6 summary. The formatter may change whitespace only.

## Five featured safeguards

| Safeguard | What it checks | Code | Offline tests |
| --- | --- | --- | --- |
| Citation verification | Looks up bibliography titles and checks title similarity. Missing keys and unverified entries block the integrity gate. | `ars_port/mechanisms/citation_verification.py`, `CitationVerifier.verify` and `decide_match`; `ars_port/gates.py`, `check_citations` | `tests/test_citation_verification.py` and `tests/test_gates.py` |
| Integrity verdict | Counts reported findings and citation findings. Stage 2.5 allows minor notes. Stage 4.5 requires no findings. | `ars_port/mechanisms/integrity_gate.py`, `integrity_verdict`; `ars_port/gates.py`, `integrity_input` | `tests/test_integrity_gate.py`, `tests/test_gates.py`, `tests/test_pipeline.py` |
| Seven failure modes | Tracks M1 through M7. Suspected modes block. Missing evidence blocks for M1, M3, M5, and M6. | `ars_port/mechanisms/failure_modes.py`, `FailureModeChecklist.is_blocked`; `ars_port/gates.py`, `apply_failure_modes` | `tests/test_failure_modes.py` and `tests/test_gates.py` |
| Anti-sycophancy rules | Scores rebuttals and compares review scores. The full pipeline records score changes and uses an early stop rule. | `ars_port/mechanisms/anti_sycophancy.py`, `DevilsAdvocateLedger.receive_rebuttal`, `score_regression`, `early_stop_ok` | `tests/test_anti_sycophancy.py` |
| Reproducibility record | Hashes prompts and a material list, then checks the record and its required uncertainty statement. | `ars_port/mechanisms/repro_lock.py`, `ReproLock.build` and `lint_repro_lock` | `tests/test_repro_lock.py` |

These are five mechanism groups, not every check in the repository. Pipeline rubric fingerprints in writer input, state transitions, the editorial decision, and the formatter text comparison have separate Python checks. The first three groups can block a full run. The rebuttal scoring method is tested but is not called by the full pipeline. Score regression is logged, not blocked. The reproducibility check runs at Stage 6 and cannot stop a run.

## Quick start

Use Python 3.10 or newer. Each command creates a local `.venv` if needed, installs `requirements.txt`, runs pytest, and runs six offline stress cases.

Windows

```powershell
py -3 scripts/run_all.py
```

macOS / Linux

```bash
python3 scripts/run_all.py
```

If the default Python is older than 3.10, name a newer one, for example `py -3.11` on Windows or `python3.11` on macOS and Linux.

On Debian or Ubuntu, `python3 -m venv` needs the `python3-venv` package. If a run failed before that package was installed, delete the `.venv` folder and run the command again.

Dependency installation may contact a package index. The tests and stress cases need no API key. Stress uses the real SDK runner with a local fake model and an offline citation fixture. It includes a changed title that passes and exposes a known limit.

## Live run

Copy `.env.example` to `.env` and set `OPENAI_API_KEY` in `.env`. The example disables SDK tracing. `ARS_MODEL` can override the default `gpt-5.5` in `ars_port/config.py`. `ARS_REASONING_EFFORT` (for example `medium`) sets the reasoning effort for reasoning models; when it is set, the per-agent temperature is not sent. `ARS_OMIT_TEMPERATURE=1` leaves out the temperature for models that do not accept one. Other providers can be used through the SDK LiteLLM extension (`pip install "openai-agents[litellm]==0.17.2" "openai==2.37.0"`, pinned because the unpinned extra upgrades `openai`), for example `ARS_MODEL=litellm/anthropic/<model>` with `ANTHROPIC_API_KEY` set. `S2_API_KEY` is optional.

Windows

```powershell
.\.venv\Scripts\python.exe -m ars_port.cli plan "Your research topic"
```

macOS / Linux

```bash
./.venv/bin/python -m ars_port.cli plan "Your research topic"
```

Without `OPENAI_API_KEY` and without a `litellm/` model, `plan` uses stub artifacts and says so. A live run calls the model and queries Semantic Scholar for each bibliography entry at both integrity stages.

## Results of the live runs

On 2026-12-05 I ran `plan` once with a GPT model and once with a Claude model, on the same topic and the same code. The topic was "How stable are leaderboard rankings of LLM agents on machine learning engineering tasks when the backbone model is swapped?" No `S2_API_KEY` was set. The agent outputs, the stage summary and per-call token counts are in `live_runs/2026-12-05/`; they were recorded with `scripts/record_live_run.py`.

| | GPT | Claude |
|---|---|---|
| Model | `gpt-6.2-astra`, reasoning effort medium | `claude-opus-5-5` through LiteLLM, reasoning effort medium |
| Stages completed | 1 RESEARCH, 2 WRITE, 6 SUMMARY | 1 RESEARCH, 2 WRITE, 6 SUMMARY |
| Stopped at | Stage 2.5 integrity gate | Stage 2.5 integrity gate |
| Draft | Evaluation protocol, about 1,260 words, 4 references | Evaluation protocol, about 4,660 words, 26 references |
| Citations checked by Semantic Scholar | 0 of 4 verified, 4 lookups unavailable | 8 of 26 verified, 18 lookups unavailable |
| Integrity report | FAIL. Citation existence, citation context and verbatim overlap could not be confirmed without source records. One minor note on protocol details. | FAIL. Citation existence could not be confirmed without source records. Minor notes on truncated author lists, an uncited opening claim, an overstated provenance note and unconfirmed claim characterizations. |
| Failure modes | M1 blocks with insufficient evidence. M2 and M4 insufficient evidence, non-blocking. Others clear. | M1 blocks with insufficient evidence. M2 insufficient evidence, non-blocking. Others clear. |
| Editorial decision | None, because review was not reached | None, because review was not reached |
| Model calls and tokens | 6 calls, 11,130 input and 6,452 output | 6 calls, 60,117 input and 40,980 output |
| Cost | US$0.36, the increase on the OpenAI usage page during this run | About US$1.06, computed from the logged tokens at list price (US$4 and US$20 per million input and output tokens). The console bill does not separate this run. |
| Wall time | 5 minutes | 18 minutes, mostly citation lookups with retries |

Both runs stopped at the Stage 2.5 integrity gate for two reasons. Most citation lookups were unavailable without an `S2_API_KEY` (earlier attempts that day received HTTP 429 responses), and unavailable lookups block. The drafts are protocols with no experiment or run logs behind them, so the integrity agent could not clear M1 (a bug that passes AI self-review). Neither run reached review, revision or formatting, so no live run has yet passed Stage 2.5; Stages 3 to 5 are covered only by the tests and the offline stress cases with a fake model. The provider reported reasoning tokens for two of the six GPT calls (364 and 159) and none for the others.

Draft word counts were measured from the section text. The Claude draft describes itself as a pre-registered protocol; nothing was registered.

Earlier live attempts on the same day found four problems, which are fixed in this version.

- The writer input check used plain words such as "rubric" as leak markers. A methodology plan that said "use a prespecified rubric" stopped the first GPT run at Stage 2 with an exception. The check now matches fingerprints of the pipeline's own rubric, and a breach stops the run through the normal gate path.
- The integrity agent received only the codes M1 to M7, not their meanings. The GPT verifier marked all seven as insufficient evidence for that reason. The definitions are now in its instructions.
- Semantic Scholar returned HTTP 429 for most lookups without an API key. Retries now follow `Retry-After`, and the stop message separates unavailable lookups from sources that were not found.
- Installing the LiteLLM extension upgraded `openai` to 2.54, which broke usage parsing in `openai-agents` 0.17.2. `requirements.txt` now pins the tested versions.

## Limits

- The bibliography agent has no search tool. Its literature output alone does not establish that a source exists.
- Citation checking reads bibliography entries and `cited_keys`. It does not extract citations from draft prose or compare a body claim with its source.
- Title similarity uses a 0.70 threshold. A changed claim can retain a similar title and pass. Year breaks ties but is not validated. Authors and DOI are not checked in the full pipeline. The DOI mismatch branch is only in the standalone matcher.
- An unavailable Semantic Scholar lookup counts as unverified and blocks. A 429 response gets up to five attempts. There is no web search fallback, so without an `S2_API_KEY` most lookups in a live run can be unavailable.
- The integrity agent sees the draft and bibliography, not the Semantic Scholar results. Its own NOT_FOUND notes are its judgment; the citation gate decision comes from the lookups.
- The integrity and failure mode rules evaluate agent reports. A false clean report can pass. The word overlap helper is tested but not wired into the pipeline.
- Writer and reviewer calls are separate. The writer check matches known fingerprints of this pipeline's own scoring rubric and registered exact Layer3 text. It does not detect paraphrased leaks.
- Live LLM output is not byte reproducible. The Stage 6 record stores configuration hashes, not a replay guarantee. Model or schema exceptions can end a run before that summary.

## Provenance

Based on [Academic Research Skills](https://github.com/Imbad0202/academic-research-skills) by Cheng-I Wu (CC BY-NC 4.0). I designed the port, the gates and the tests, and implemented them with the help of AI coding assistants.

See `NOTICE.md` for changes and `LICENSE` for license terms.

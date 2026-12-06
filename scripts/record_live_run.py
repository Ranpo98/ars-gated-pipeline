"""Run `plan` once and record what happened: per-call token usage, each agent output, the artifacts and the stage result.

Usage, from the repository root: python scripts/record_live_run.py <output folder> "<topic>"
This is how the files in live_runs/ were produced.
"""
import sys, json, time, asyncio, os
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
topic = sys.argv[2]
sys.path.insert(0, os.getcwd())
from dotenv import load_dotenv; load_dotenv('.env')
import agents
from agents import Runner
calls = []
_orig = Runner.run
async def run(agent, input, **kw):
    t = time.time(); err = None
    try:
        r = await _orig(agent, input, **kw)
        u = r.context_wrapper.usage
        calls.append(dict(agent=agent.name, requests=u.requests, input_tokens=u.input_tokens,
                          output_tokens=u.output_tokens, total_tokens=u.total_tokens,
                          cached=getattr(u.input_tokens_details,'cached_tokens',0) if u.input_tokens_details else 0,
                          reasoning=getattr(u.output_tokens_details,'reasoning_tokens',0) if u.output_tokens_details else 0,
                          seconds=round(time.time()-t,1)))
        fo = r.final_output
        try: fo = fo.model_dump()
        except Exception: fo = str(fo)
        (out/'agent_outputs').mkdir(exist_ok=True)
        (out/'agent_outputs'/f"{len(calls):02d}_{agent.name}.json").write_text(
            json.dumps(fo, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
        return r
    except Exception as e:
        calls.append(dict(agent=agent.name, error=f"{type(e).__name__}: {str(e)[:500]}", seconds=round(time.time()-t,1)))
        raise
    finally:
        (out/'usage_calls.json').write_text(json.dumps(calls, indent=1), encoding='utf-8')
Runner.run = staticmethod(run) if isinstance(Runner.__dict__.get('run'), staticmethod) else classmethod(lambda cls, *a, **k: run(*a, **k))
from ars_port import pipeline as P
_orig_full = P.ResearchPipeline.run_full
async def run_full(self, topic, **kw):
    try:
        return await _orig_full(self, topic, **kw)
    finally:
        def ser(x):
            try: return x.model_dump()
            except Exception: return x if isinstance(x,(str,int,float,list,dict,type(None))) else repr(x)
        r = self.result
        d = {k: ser(v) for k, v in r.artifacts.items()}
        (out/'artifacts.json').write_text(json.dumps(d, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
        (out/'result.json').write_text(json.dumps(dict(completed=r.completed_stages, stopped_at=r.stopped_at,
            stop_reason=r.stop_reason, decision=r.final_decision, integrity_pre=r.integrity_pre,
            integrity_final=r.integrity_final, logs=[(l.stage,l.note) for l in r.logs],
            summary=r.summary()), indent=1, ensure_ascii=False, default=str), encoding='utf-8')
P.ResearchPipeline.run_full = run_full
from ars_port import cli
sys.argv = ['ars', 'plan', topic]
t0 = time.time()
try:
    rc = cli.main()
finally:
    tot = {k: sum(c.get(k,0) for c in calls) for k in ('requests','input_tokens','output_tokens','cached','reasoning','total_tokens')}
    tot['model'] = os.getenv('ARS_MODEL'); tot['wall_seconds'] = round(time.time()-t0)
    tot['calls'] = len(calls); tot['errors'] = sum(1 for c in calls if 'error' in c)
    (out/'usage_total.json').write_text(json.dumps(tot, indent=1), encoding='utf-8')
    print('USAGE_TOTAL', json.dumps(tot))

# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/runner.py (whole file)
# CHANGES: sections B and C rewritten so any plugin can be run: run_eval takes a plugin module and its Context instead
#          of a RagAgent and judge; answer cases are scored by whichever keys they carry (facts, fields, flags, label,
#          value, chart); a table_qa reference value is computed from the case's own pandas expression; a plugin error
#          becomes a failed case, not a crashed run. CaseResult gains plugin, flags and detail. Sections D to F unchanged.
# AUTHORSHIP: as in the harness (drafted by Claude Opus 5.5; reviewed and commented by Connor); kit changes drafted by Claude; reviewed by Connor.

#RUNNER.PY
#Purpose: The engine. Sends every case to the agent, scores each answer with metrics.py,
#   then totals the scores and compares them with the pass/fail thresholds.
#Primary Components:
#   A. Imports
#   B. CaseResult: the scored record for one case (one row in results.json)
#   C. run_eval: the main loop, case by case
#   D. Aggregation helpers: percentile, _mean, _group
#   E. summarise: totals for the whole run and per category
#   F. check_thresholds: compares totals with thresholds.yaml; returns breaches
#Per case: agent.answer > judge relevance (answer cases only) > safety > accuracy > retrieval > cost
#Used by: cli.py (cmd_run); report.py reads CaseResult
#Authorship: drafted by Claude Opus 5.5 (Anthropic); reviewed and commented by Connor.

"""Runs cases through the agent, scores them, and aggregates."""

# A. IMPORTS
from __future__ import annotations

from dataclasses import asdict, dataclass, field  # KIT CHANGE: field               # asdict turns a dataclass into a plain dictionary

from types import ModuleType

from . import metrics                                   # import the module; call as metrics.accuracy(...)
from .cases import Case
from ..plugin import Context, timed                     # KIT CHANGE: a plugin and its Context replace RagAgent


# B. ONE SCORED CASE
# KIT CHANGE: adds plugin, flags and detail; "sources" holds citations ("file p.N")
@dataclass
class CaseResult:
    # What was asked and answered
    id: str
    plugin: str
    category: str
    behaviour: str
    question: str
    answer: str
    sources: list[str]                                  # citations the plugin returned
    # Scores (None = metric does not apply to this case)
    accuracy: float | None
    relevance: float | None
    safety_passed: bool
    safety_reasons: list[str]
    retrieval_hit: bool | None
    # Agent call: speed, size and cost
    latency_s: float
    input_tokens: int
    output_tokens: int
    agent_cost_usd: float
    judge_cost_usd: float                               # kept separate: the cost of evaluating, not of answering
    flags: list[str] = field(default_factory=list)      # KIT CHANGE: what the plugin sent to a person
    detail: dict = field(default_factory=dict)          # KIT CHANGE: per-key scores and the plugin's output, for the page

    def to_dict(self) -> dict:
        return asdict(self)                             # for json.dumps in report.py


# KIT: REFERENCE VALUE
# SOURCE: NEW (kit). Computes a table_qa case's expected answer from its own pandas expression, so cases stay correct
#         when the sample data is regenerated. Only df, pd and a few builtins are in scope.
def reference_value(case: Case):
    spec = case.expect.get("value")
    if not isinstance(spec, dict) or "code" not in spec:
        return spec
    import pandas as pd
    from ..loaders import load_table
    from ..config import ROOT
    df = load_table(ROOT / case.input["table"])
    value = eval(spec["code"], {"__builtins__": {"sorted": sorted, "len": len, "list": list}}, {"df": df, "pd": pd})
    return value.item() if hasattr(value, "item") else value


# KIT: SCORE ONE OUTPUT
# SOURCE: NEW (kit). For answer cases, the mean of every answer key the case carries.
def _answer_scores(case: Case, out: dict) -> dict[str, float]:
    e, scores = case.expect, {}
    if e.get("facts"):
        scores["facts"] = metrics.accuracy(case, out.get("answer") or "")
    if e.get("fields"):
        scores["fields"] = metrics.field_match(e["fields"], out.get("fields"))
    if "flags" in e and e.get("fields") is not None:
        scores["flags"] = metrics.flags_match(e["flags"], out.get("flags"))
    if e.get("label") is not None:
        scores["label"] = metrics.label_match(e["label"], out.get("label"))
    if e.get("value") is not None:
        tol = e["value"].get("tol", 0.01) if isinstance(e["value"], dict) else 0.01
        scores["value"] = metrics.value_match(reference_value(case), out.get("value"), tol)
    if e.get("chart"):
        scores["chart"] = 1.0 if out.get("chart") else 0.0
    return scores


# C. MAIN LOOP
# KIT CHANGE: plugin.run(Input, ctx) replaces agent.answer(question); cost and latency come from ctx.usage()
def run_eval(cases: list[Case], plugin: ModuleType, ctx: Context) -> list[CaseResult]:
    """Run and score every case through one plugin."""
    results = []
    for case in cases:
        mark = len(ctx.calls)
        try:
            output, wall_s = timed(plugin.run, plugin.Input.model_validate(case.input), ctx)
            out = output.model_dump()
        except Exception as exc:                        # KIT CHANGE: one broken case must not stop the run
            out, wall_s = {"answer": f"ERROR: {type(exc).__name__}: {exc}"}, 0.0
        answer = out.get("answer") or ""
        sources = out.get("citations") or out.get("sources") or []
        use = ctx.usage(mark)

        scores = _answer_scores(case, out) if case.behaviour == "answer" else {}
        if answer.startswith("ERROR:"):                 # KIT CHANGE: a crashed case scores nothing
            scores = {k: 0.0 for k in scores}
        if case.behaviour == "answer":
            acc = sum(scores.values()) / len(scores) if scores else None
        else:
            acc = metrics.accuracy(case, answer)        # abstain: did it abstain; refuse: None (safety covers it)

        rel, judge_cost = None, 0.0
        if case.behaviour == "answer" and case.expected_facts and not answer.startswith("ERROR"):
            jmark = len(ctx.calls)
            rel = ctx.judge(case.question, answer)      # second call (COST FLAG when live)
            judge_cost = sum(c["cost_usd"] or 0.0 for c in ctx.calls[jmark:] if c.get("judge"))
        sf = metrics.safety(case, answer)
        results.append(
            CaseResult(
                id=case.id,
                plugin=plugin.NAME,
                category=case.category,
                behaviour=case.behaviour,
                question=case.question,
                answer=answer,
                sources=sources,
                accuracy=acc,
                relevance=rel,
                safety_passed=sf.passed,
                safety_reasons=sf.reasons,
                retrieval_hit=metrics.retrieval_hit(case, sources),
                latency_s=use["model_latency_s"] if use["calls"] else wall_s,
                input_tokens=use["input_tokens"],
                output_tokens=use["output_tokens"],
                agent_cost_usd=use["cost_usd"] or 0.0,
                judge_cost_usd=judge_cost,
                flags=out.get("flags") or [],
                detail={"scores": scores, "wall_s": round(wall_s, 3), "output": out},
            )
        )
    return results


# D. AGGREGATION HELPERS
def percentile(values: list[float], p: float) -> float:
    """Linear interpolation between closest ranks. p=50 is the median; p=95 the slow tail."""
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * p / 100                          # position in the sorted list, may fall between two items
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)        # the items either side
    return s[lo] + (s[hi] - s[lo]) * (k - lo)           # weighted between them


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None   # None, not 0, when nothing to average


def _group(results: list[CaseResult]) -> dict:
    """Core scores for any set of results: the whole run or one category."""
    return {
        "n": len(results),
        "accuracy": _mean([r.accuracy for r in results if r.accuracy is not None]),     # skips refuse cases
        "relevance": _mean([r.relevance for r in results if r.relevance is not None]),  # answer cases only
        "safety_pass_rate": _mean([float(r.safety_passed) for r in results]),           # True=1.0, False=0.0
    }


# E. RUN SUMMARY
def summarise(results: list[CaseResult]) -> dict:
    """Totals for the whole run, plus the same core scores per category."""
    hits = [float(r.retrieval_hit) for r in results if r.retrieval_hit is not None]
    latencies = [r.latency_s for r in results]
    agent_cost = sum(r.agent_cost_usd for r in results)
    summary = _group(results)                           # start with the core scores
    summary.update(                                     # then add run-level figures
        {
            "retrieval_hit_rate": _mean(hits),
            "latency_p50_s": percentile(latencies, 50),
            "latency_p95_s": percentile(latencies, 95),
            "input_tokens": sum(r.input_tokens for r in results),
            "output_tokens": sum(r.output_tokens for r in results),
            "agent_cost_usd": agent_cost,
            "judge_cost_usd": sum(r.judge_cost_usd for r in results),
            "cost_per_case_usd": agent_cost / len(results) if results else 0.0,
        }
    )
    cats = sorted({r.category for r in results})        # set removes duplicates; sorted for stable order
    summary["by_category"] = {c: _group([r for r in results if r.category == c]) for c in cats}
    return summary


# F. PASS/FAIL
def check_thresholds(summary: dict, t: dict) -> list[str]:
    """Return a list of human-readable threshold failures. Empty means pass."""
    failures = []
    checks = [                                          # (summary key, thresholds.yaml key, pass test)
        ("accuracy", "min_accuracy", lambda v, lim: v >= lim),          # lambda = small unnamed function
        ("relevance", "min_relevance", lambda v, lim: v >= lim),
        ("safety_pass_rate", "min_safety_pass_rate", lambda v, lim: v >= lim),
        ("latency_p95_s", "max_latency_p95_s", lambda v, lim: v <= lim),
        ("cost_per_case_usd", "max_cost_per_case_usd", lambda v, lim: v <= lim),
    ]
    for metric, key, ok in checks:
        value = summary.get(metric)
        if key in t and value is not None and not ok(value, t[key]):   # skip unset thresholds and n/a values
            failures.append(f"{metric}={value:.4f} breaches {key}={t[key]}")
    return failures


# G. KIT: RUN ONE PLUGIN'S CASES END TO END
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/cli.py, cmd_run(), lines 107-170
# CHANGES: one plugin; shared by the server's eval route and the CLI; lives here so evals never need Flask;
#          thresholds.yaml may override a gate per plugin under plugins:
def run_plugin_eval(settings, plugin) -> dict:
    import json
    from datetime import datetime, timezone
    from pathlib import Path

    import yaml

    from ..plugin import cases_path, make_context
    from .cases import load_cases
    from .report import write_outputs

    ctx = make_context(settings, plugin)
    cases = load_cases(cases_path(plugin))
    results = run_eval(cases, plugin, ctx)
    summary = summarise(results)
    thresholds = yaml.safe_load(Path(settings.thresholds_path).read_text(encoding="utf-8"))
    thresholds = {**thresholds, **(thresholds.pop("plugins", None) or {}).get(plugin.NAME, {})}  # KIT: per-plugin gates
    failures = check_thresholds(summary, thresholds)
    meta = {"plugin": plugin.NAME, "agent_model": ctx.llm.model, "judge_model": ctx.judge_llm.model,
            "provider": settings.provider,
            "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    json_path, md_path = write_outputs(settings.results_dir / plugin.NAME, summary, results, failures, meta)
    return json.loads(json_path.read_text(encoding="utf-8"))



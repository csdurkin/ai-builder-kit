#PLUGIN.PY
#Purpose: The contract every task plugin meets, the Context the core hands it, and the registry that finds plugins.
#
#A PLUGIN is one module in src/kit/plugins/ with:
#   NAME, TITLE, DESCRIPTION          strings; NAME is url-safe and becomes POST /api/<NAME>
#   Input, Output                     Pydantic models (request and response)
#   SAMPLES                           list of valid Input payloads (page example buttons, `make demo`)
#   run(inp, ctx) -> Output           the task
#   mock_reply(system, user) -> str   what the offline mock model says for this plugin
#   RANK (optional)                   problem number; orders the tabs
#   on_decision(row, decision, ctx) (optional)  called when a person approves or rejects this plugin's queue item
#   VIEW (optional)                   which UI components the shell composes, e.g. {"input": "chat", "output": ["answer", "citations"]}
#   cases beside it: <NAME>.cases.yaml
#
#STANDARD OUTPUT FIELDS: the shell and the scorers recognise these names on any Output model. Use the ones that fit.
#   answer: str          text shown in chat; scored for facts, refusal and safety
#   citations: list[str] "file p.N" sources; scored for retrieval hit
#   fields: dict         extracted values; scored by field_match
#   confidence: dict     per-field confidence, 0 to 1
#   flags: list[str]     fields or items a person must check
#   label: str           a class or route; scored by label_match
#   value: any           a computed result; scored by value_match
#   rows: list[dict]     a table to show
#   chart: dict          {"type": "bar"|"line", "x": [...], "y": [...], "title": str}
#   code: str            generated code, shown so the reader can check it
#   review_id: str       set when the item went to the human review queue
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

import importlib
import pkgutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from .cache import Cache, CachedClient
from .config import Settings
from .loaders import Chunk, load_dir
from .pricing import cost_usd, load_models
from .providers import LLMClient, LLMResult, make_client, mock_judge_handler
from .storage import AuditLog, Store

_CORPUS: dict[str, list[Chunk]] = {}


def reload_corpus() -> None:
    _CORPUS.clear()


REQUIRED = ("NAME", "TITLE", "DESCRIPTION", "Input", "Output", "SAMPLES", "run", "mock_reply")


# CONTEXT
# SOURCE: NEW (kit). Gathers what the harness's cli.cmd_run() built by hand for one agent
#         (csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb src/llm_eval/cli.py lines 107-170:
#         models registry, agent and judge clients) so every plugin gets the same services.
@dataclass
class Context:
    settings: Settings
    plugin: str
    llm: LLMClient
    judge_llm: LLMClient
    models: dict
    store: Store
    audit: AuditLog
    calls: list[dict] = field(default_factory=list)       # every model call in this context: tokens, latency, cost

    @property
    def corpus(self) -> list[Chunk]:
        """Documents in data/docs plus data/uploads, loaded once per process and shared; reload_corpus() refreshes."""
        key = str(self.settings.data_dir)
        if key not in _CORPUS:
            _CORPUS[key] = load_dir(self.settings.data_dir / "docs") + load_dir(self.settings.data_dir / "uploads")
        return _CORPUS[key]

    def _cost(self, r: LLMResult) -> float | None:
        try:
            return cost_usd(self.models, r.model, r.input_tokens, r.output_tokens)
        except KeyError:
            return None                                 # unknown model: cost shown as n/a, never guessed

    def complete(self, system: str, user: str, max_tokens: int = 1024) -> LLMResult:
        r = self.llm.complete(system, user, max_tokens)
        cost = self._cost(r)
        self.calls.append({"model": r.model, "input_tokens": r.input_tokens, "output_tokens": r.output_tokens,
                           "latency_s": r.latency_s, "cost_usd": cost, "filtered": r.filtered})
        self.audit.append("ai", "model_call", self.plugin, detail={
            "model": r.model, "output": r.text[:500], "cost_usd": cost, "filtered": r.filtered})
        return r

    def judge(self, question: str, answer: str) -> float | None:
        from .evals.metrics import relevance             # imported here: evals imports this module
        try:
            score, r = relevance(self.judge_llm, question, answer)
        except ValueError:
            return None
        self.calls.append({"model": r.model, "input_tokens": r.input_tokens, "output_tokens": r.output_tokens,
                           "latency_s": r.latency_s, "cost_usd": self._cost(r), "judge": True})
        return score

    def queue(self, item: dict, reason: str) -> str:
        """Send an item to the human review queue; returns its id."""
        rid = self.store.add("queue", {**item, "plugin": self.plugin, "status": "pending", "reason": reason})
        self.audit.append("ai", "sent_to_review", self.plugin, rid, {"reason": reason})
        return rid

    def usage(self, since: int = 0) -> dict:
        """Totals for calls[since:], for the response meta and the eval runner."""
        calls = [c for c in self.calls[since:] if not c.get("judge")]
        costs = [c["cost_usd"] for c in calls if c["cost_usd"] is not None]
        return {"calls": len(calls), "input_tokens": sum(c["input_tokens"] for c in calls),
                "output_tokens": sum(c["output_tokens"] for c in calls),
                "model_latency_s": sum(c["latency_s"] for c in calls),
                "cost_usd": sum(costs) if len(costs) == len(calls) else None}


# DISCOVER
# SOURCE: NEW (kit)
def discover(package: str = "kit.plugins") -> dict[str, ModuleType]:
    """Import every module in the plugins package and check it meets the contract. Modules starting with "_" are skipped."""
    pkg = importlib.import_module(package)
    found: dict[str, ModuleType] = {}
    for info in pkgutil.iter_modules(pkg.__path__):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{package}.{info.name}")
        missing = [a for a in REQUIRED if not hasattr(module, a)]
        if missing:
            raise TypeError(f"Plugin {info.name} is missing {missing}; see src/kit/core/plugin.py")
        if module.NAME in found:
            raise ValueError(f"Two plugins share the name {module.NAME!r}")
        found[module.NAME] = module
    # optional RANK (the problem number) orders the tabs; plugins without one follow, by name
    return dict(sorted(found.items(), key=lambda kv: (getattr(kv[1], "RANK", 99), kv[0])))


def cases_path(plugin: ModuleType) -> Path:
    return Path(plugin.__file__).with_name(f"{plugin.NAME}.cases.yaml")


# MAKE CONTEXT
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/cli.py, cmd_run(), lines 107-125 (load the models registry, build agent and judge clients,
#         mock handlers when the provider is mock)
# CHANGES: the mock handler comes from the plugin; the agent client is wrapped in the reply cache;
#          storage and audit log are attached
_SHARED: dict[str, object] = {}

def make_context(settings: Settings, plugin: ModuleType) -> Context:
    state = settings.state_dir
    key = str(state)
    if key not in _SHARED:                                       # one cache, store and log per state folder
        _SHARED[key] = (Cache(state / "cache.jsonl", settings.cache_mode), Store(state / "store"),
                        AuditLog(state / "audit.jsonl"), load_models(settings.models_path))
    cache, store, audit, models = _SHARED[key]
    cache.mode = settings.cache_mode
    agent = make_client(settings.provider, settings.agent_model, plugin.mock_reply, models, "mock-agent")
    judge = make_client(settings.provider, settings.judge_model, mock_judge_handler, models, "mock-judge")
    llm = agent if settings.provider == "mock" else CachedClient(agent, cache)   # the mock is free and instant: no cache
    return Context(settings=settings, plugin=plugin.NAME, llm=llm, judge_llm=judge,
                   models=models, store=store, audit=audit)


def timed(fn, *args):
    """Run fn(*args); return (result, wall-clock seconds)."""
    start = time.perf_counter()
    out = fn(*args)
    return out, time.perf_counter() - start

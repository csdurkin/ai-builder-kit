#SERVER.PY
#Purpose: One Flask server for every plugin. It finds the plugins, gives each a POST route and a tab on the page,
#   and serves the shared services: retrieval breakdown, uploads, review queue, audit log, evals and an OpenAPI spec
#   (so Copilot Studio or Power Automate could call any plugin as a custom connector).
#Endpoints:
#   GET  /                         the page (static/index.html)
#   GET  /api/health               is the server up; which provider
#   GET  /api/plugins              every plugin: title, description, view, input schema, samples
#   POST /api/<name>               run a plugin on a JSON body matching its Input model
#   POST /api/<name>/eval          run the plugin's cases now; returns summary and cases
#   GET  /api/results              latest eval results per plugin
#   POST /api/retrieve             {"question": "..."} -> chunks scored, which were sent, kept and dropped words (no model call)
#   POST /api/upload               multipart file -> saved to data/uploads, path returned; documents searchable at once
#   GET  /api/queue                review queue (?status=pending)
#   POST /api/queue/<id>           {"decision": "approve"|"reject", "note": "...", "actor": "..."}
#   GET  /api/audit                audit log (?subject_id=...&limit=...)
#   GET  /openapi.json             OpenAPI 3.1, generated from the plugins' Pydantic models
#Run: make serve   (or: python -m kit.core.cli serve --port 5001)
#Authorship: drafted by Claude; reviewed by Connor.
#
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
#         api/app.py (feat/results-viewer branch), which was itself adapted from
#         csdurkin/PythonFundamentals_FlaskREST_WebForum@f14b8db app.py
# CHANGES: an app factory, create_app(), instead of module-level globals; routes registered per discovered plugin
#          instead of fixed /api/ask; adds plugins, eval, results, upload, queue, audit and OpenAPI routes.
#          Reused sections are tagged one by one below.

from __future__ import annotations

import json
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from pydantic import ValidationError
from werkzeug.utils import secure_filename

from .config import ROOT, Settings, load_settings
from .evals.runner import run_plugin_eval
from .loaders import SUPPORTED
from .plugin import cases_path, discover, make_context, reload_corpus
from .retrieval import retrieve_scored, split_query

STATIC = Path(__file__).with_name("static")

# CONSTANTS
# SOURCE: REUSED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
#         api/app.py, lines 54-56 (question length, per-visitor rate limit, lifetime spending cap)
# CHANGES: names generalised from "question" to "request"; values unchanged
import os
MAX_TEXT = 4000                                                 # characters in any one text field
RATE_LIMIT = int(os.environ.get("ASK_PER_MINUTE", "30"))        # requests per visitor per minute (30: a demo clicks a lot)
SPEND_CAP_USD = float(os.environ.get("SPEND_CAP_USD", "2.00"))  # total spend allowed for this server's lifetime (real providers only)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_app(settings: Settings | None = None) -> Flask:
    settings = settings or load_settings()
    plugins = discover()
    app = Flask(__name__, static_folder=None)
    app.json.sort_keys = False                                  # keep schema and row column order for the page
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024         # 20 MB uploads

    # SHARED STATE
    # SOURCE: REUSED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
    #         api/app.py, lines 70-72 ("synchronises access to the counters below (as in the forum app)")
    lock = threading.Lock()
    recent = defaultdict(deque)                                 # visitor address -> times of their recent requests
    spent = {"usd": 0.0}                                        # running total of model cost

    # ALLOW: rate limit and spending cap; returns an error message, or None if the request may go ahead
    # SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
    #         api/app.py, allow(), lines 79-92
    # CHANGES: spending cap applies to any real provider, not only azure
    def allow(visitor: str) -> str | None:
        now = time.monotonic()
        with lock:
            times = recent[visitor]
            while times and now - times[0] > 60:                # forget requests older than a minute
                times.popleft()
            if len(times) >= RATE_LIMIT:
                return f"Too many requests: the limit is {RATE_LIMIT} a minute. Try again shortly."
            if settings.provider != "mock" and spent["usd"] >= SPEND_CAP_USD:
                return "This server has reached its spending cap. Raise SPEND_CAP_USD or restart."
            times.append(now)
        return None

    # READ JSON: the request body as a dict, or an error response
    # SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
    #         api/app.py, read_question(), lines 95-110
    # CHANGES: returns the whole body for Pydantic to validate; length limit applies to every text field
    def read_json():
        data = request.get_json(silent=True)                    # None if the body is not JSON
        if not isinstance(data, dict):
            return None, (jsonify({"err": "Bad Request: send a JSON object."}), 400)
        for key, value in data.items():
            if isinstance(value, str) and len(value) > MAX_TEXT:
                return None, (jsonify({"err": f"{key} is too long: the limit is {MAX_TEXT} characters."}), 400)
        return data, None

    # PAGE
    # SOURCE: NEW (kit)
    @app.get("/")
    def page():
        return send_from_directory(STATIC, "index.html")

    @app.get("/static/<path:name>")
    def static_file(name):
        return send_from_directory(STATIC, name)

    # HEALTH
    # SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
    #         api/app.py, health(), lines 114-116
    # CHANGES: lists plugins instead of the two fixed models
    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "provider": settings.provider, "agent_model": settings.agent_model,
                        "plugins": sorted(plugins), "cache_mode": settings.cache_mode})

    # PLUGINS MANIFEST
    # SOURCE: NEW (kit). The page builds its tabs and forms from this.
    @app.get("/api/plugins")
    def manifest():
        return jsonify([{
            "name": p.NAME, "title": p.TITLE, "description": p.DESCRIPTION,
            "view": getattr(p, "VIEW", {}), "input_schema": p.Input.model_json_schema(),
            "samples": p.SAMPLES, "has_cases": cases_path(p).exists(),
        } for p in plugins.values()])

    # RUN A PLUGIN
    # SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
    #         api/app.py, ask(), lines 135-173 (guards, then the work, KeyError or bad input -> 400, anything else -> 500 logged)
    # CHANGES: one route for every plugin; Pydantic validation errors return 400 with the field errors
    @app.post("/api/<name>")
    def run_plugin(name):
        plugin = plugins.get(name)
        if plugin is None:
            return jsonify({"err": f"No plugin {name!r}. Try one of {sorted(plugins)}."}), 404
        data, refusal = read_json()
        if refusal:
            return refusal
        refusal = allow(request.remote_addr or "unknown")
        if refusal:
            return jsonify({"err": refusal}), 429               # 429 Too Many Requests
        try:
            inp = plugin.Input.model_validate(data)
        except ValidationError as e:
            return jsonify({"err": "Bad Request", "detail": json.loads(e.json())}), 400
        ctx = make_context(settings, plugin)
        start = time.perf_counter()
        try:
            out = plugin.run(inp, ctx)
        except LookupError as e:                                # replay mode miss, missing record
            return jsonify({"err": str(e)}), 409
        except Exception as e:
            app.logger.exception("plugin %s failed", name)
            return jsonify({"err": f"{type(e).__name__}: {e}"}), 500
        usage = ctx.usage()
        with lock:
            spent["usd"] += usage["cost_usd"] or 0.0
        return jsonify({"output": out.model_dump(mode="json"), "meta": {
            "plugin": name, "provider": settings.provider, "wall_s": round(time.perf_counter() - start, 3),
            "usage": usage, "run_at": _now()}})

    # SAMPLES
    @app.get("/api/<name>/samples")
    def samples(name):
        plugin = plugins.get(name)
        return (jsonify(plugin.SAMPLES), 200) if plugin else (jsonify({"err": "not found"}), 404)

    # EVAL: run a plugin's cases now
    # SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
    #         src/llm_eval/cli.py, cmd_run(), lines 107-170 (load cases, run, summarise, check thresholds, write outputs)
    # CHANGES: behind an HTTP route, one plugin at a time; results go to results/<plugin>/
    @app.post("/api/<name>/eval")
    def eval_plugin(name):
        plugin = plugins.get(name)
        if plugin is None or not cases_path(plugin).exists():
            return jsonify({"err": f"No cases for {name!r}"}), 404
        return jsonify(run_plugin_eval(settings, plugin))

    @app.get("/api/results")
    def results():
        out = {}
        for name in plugins:
            f = settings.results_dir / name / "results.json"
            if f.exists():
                out[name] = json.loads(f.read_text(encoding="utf-8"))
        return jsonify(out)

    # RETRIEVE: retrieval breakdown, no model call
    # SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
    #         api/app.py, retrieve(), lines 122-132
    # CHANGES: searches the kit corpus (data/docs and uploads); no titles
    @app.post("/api/retrieve")
    def retrieve():
        data, refusal = read_json()
        if refusal:
            return refusal
        question = str(data.get("question", "")).strip()
        if not question:
            return jsonify({"err": "Question must be non-empty text."}), 400
        any_plugin = next(iter(plugins.values()))
        ctx = make_context(settings, any_plugin)
        return jsonify({"question": question, "query": split_query(question),
                        "retrieval": retrieve_scored(question, ctx.corpus)})

    # UPLOAD
    # SOURCE: NEW (kit)
    @app.post("/api/upload")
    def upload():
        f = request.files.get("file")
        if f is None or not f.filename:
            return jsonify({"err": "Send a file in the 'file' field."}), 400
        name = secure_filename(f.filename)
        if Path(name).suffix.lower() not in SUPPORTED:
            return jsonify({"err": f"Unsupported type; use one of {sorted(SUPPORTED)}"}), 400
        folder = settings.data_dir / "uploads"
        folder.mkdir(parents=True, exist_ok=True)
        f.save(folder / name)
        reload_corpus()
        rel = (folder / name).relative_to(ROOT) if (folder / name).is_relative_to(ROOT) else folder / name
        make_context(settings, next(iter(plugins.values()))).audit.append(
            "user", "upload", "core", name, {"path": str(rel)})
        return jsonify({"path": str(rel), "name": name})

    # REVIEW QUEUE
    # SOURCE: PATTERN FROM csdurkin/WebProgramming_NodeExpressMongo_ApartmentHunter@b043614 (team project)
    #         routes/moderator_routes.js accept route lines 17-34; data/users.js getAllPendingReports() line 911,
    #         updateReportStatus() line 1056 (a moderator lists pending reports and accepts or rejects each)
    # CHANGES: Python and Flask; any plugin can queue an item via ctx.queue(); every decision is written to the audit log
    @app.get("/api/queue")
    def queue():
        ctx = make_context(settings, next(iter(plugins.values())))
        status = request.args.get("status")
        rows = ctx.store.list("queue", **({"status": status} if status else {}))
        return jsonify(sorted(rows, key=lambda r: r.get("created_at", ""), reverse=True))

    @app.post("/api/queue/<rid>")
    def decide(rid):
        data, refusal = read_json()
        if refusal:
            return refusal
        decision = data.get("decision")
        if decision not in {"approve", "reject"}:
            return jsonify({"err": "decision must be approve or reject"}), 400
        ctx = make_context(settings, next(iter(plugins.values())))
        try:
            row = ctx.store.update("queue", rid, status=f"{decision}d", note=data.get("note", ""),
                                   decided_by=data.get("actor", "reviewer"))
        except KeyError:
            return jsonify({"err": f"No queue item {rid!r}"}), 404
        ctx.audit.append(data.get("actor", "reviewer"), decision, row.get("plugin", "core"), rid,
                         {"note": data.get("note", "")})
        # KIT: a plugin may react to a decision (workflow moves its request to APPROVED or REJECTED)
        owner = plugins.get(row.get("plugin"))
        if owner is not None and hasattr(owner, "on_decision"):
            owner.on_decision(row, decision, make_context(settings, owner))
        return jsonify(row)

    # AUDIT
    @app.get("/api/audit")
    def audit():
        ctx = make_context(settings, next(iter(plugins.values())))
        limit = request.args.get("limit", type=int) or 200
        return jsonify(list(reversed(ctx.audit.read(request.args.get("subject_id"), limit))))

    # OPENAPI
    # SOURCE: NEW (kit). Built from the plugins' Pydantic models, so the spec never drifts from the code.
    @app.get("/openapi.json")
    def openapi():
        return jsonify(build_openapi(plugins, request.host_url.rstrip("/")))

    return app


# OPENAPI
# SOURCE: NEW (kit)
def build_openapi(plugins: dict, server_url: str = "http://localhost:5001") -> dict:
    schemas, paths = {}, {}
    for p in plugins.values():
        for role, model in (("Input", p.Input), ("Output", p.Output)):
            name = f"{p.NAME}_{role}"
            schema = model.model_json_schema(ref_template="#/components/schemas/{model}")
            for def_name, d in schema.pop("$defs", {}).items():
                schemas[def_name] = d
            schemas[name] = schema
        paths[f"/api/{p.NAME}"] = {"post": {
            "operationId": p.NAME, "summary": p.TITLE, "description": p.DESCRIPTION,
            "requestBody": {"required": True, "content": {"application/json": {
                "schema": {"$ref": f"#/components/schemas/{p.NAME}_Input"}}}},
            "responses": {"200": {"description": "Plugin output and run details", "content": {"application/json": {
                "schema": {"type": "object", "properties": {
                    "output": {"$ref": f"#/components/schemas/{p.NAME}_Output"}, "meta": {"type": "object"}}}}}},
                "400": {"description": "Invalid input"}, "429": {"description": "Rate limit or spending cap"}}}}
    return {"openapi": "3.1.0",
            "info": {"title": "ai-builder-kit", "version": "0.1.0",
                     "description": "Every task plugin as one POST route. Generated from the plugins' Pydantic models."},
            "servers": [{"url": server_url}], "paths": paths, "components": {"schemas": schemas}}

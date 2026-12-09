#PORTFOLIO.PY  (problem 5: "leaders have no single view of project updates")
#Purpose: Roll a folder of weekly project updates, each written in its own style, into one portfolio table: project,
#   site, RAG, next milestone and date, top risk. Red projects come first, a chart counts projects by RAG, and a short
#   summary says what needs attention. Any update the model could not read cleanly is flagged for a person.
#Flow: glob files -> extract.extract_one(project_status) per file (shared schema, checks and review threshold)
#   -> sort red, amber, green -> chart -> one model call for a two-sentence summary.
#Preliminary: reuses the extract plugin's ProjectStatus schema rather than defining its own.
#Authorship: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit). Extraction, schema and rule checks are imported from extract.py, not copied.

from __future__ import annotations

import glob
import json
import re

from pydantic import BaseModel, Field

from kit.core.config import ROOT
from kit.core.loaders import read_text
from kit.plugins import extract

NAME = "portfolio"
RANK = 5                                    # problem number; orders the tabs
TITLE = "Project rollup"
DESCRIPTION = "Rolls weekly project updates into one RAG table with milestones and risks, red projects first."
VIEW = {"input": "form", "output": ["answer", "value", "chart", "rows", "flags"]}

DEFAULT_GLOB = "data/projects/*.txt"
SAMPLES = [{"files": DEFAULT_GLOB}]
RAG_ORDER = {"red": 0, "amber": 1, "green": 2, None: 3}

SUMMARY_PROMPT = ("Write two short plain sentences for a leadership team summarising this project portfolio. "
                  "Name the red projects and their next milestone. Use only the table given.")


class Input(BaseModel):
    files: str = Field(DEFAULT_GLOB, title="Update files (glob)", description="e.g. data/projects/*.txt")


class Output(BaseModel):
    answer: str
    value: list[str] = []                   # red projects, sorted: what the evals compare
    rows: list[dict] = []
    chart: dict | None = None
    flags: list[str] = []
    review_id: str | None = None


def run(inp: Input, ctx) -> Output:
    paths = sorted(glob.glob(str(ROOT / inp.files)))
    if not paths:
        raise LookupError(f"No file matches {inp.files}")
    rows, flags = [], []
    for p in paths:
        name = p.replace(str(ROOT) + "/", "")
        fields, _, fl = extract.extract_one(read_text(p), "project_status", ctx)
        rows.append({"source": name, **fields, "flags": ", ".join(fl)})
        flags += [f"{name}:{f}" for f in fl]
    rows.sort(key=lambda r: (RAG_ORDER.get(r.get("rag"), 3), r.get("project") or ""))

    counts = {rag: sum(r.get("rag") == rag for r in rows) for rag in ("red", "amber", "green")}
    red = sorted(r["project"] for r in rows if r.get("rag") == "red" and r.get("project"))
    chart = {"type": "bar", "x": list(counts), "y": list(counts.values()), "title": "Projects by RAG status"}

    table = "\n".join(f"{r.get('project')} | {r.get('rag')} | {r.get('next_milestone')} | {r.get('milestone_date')}"
                      for r in rows)
    summary = ctx.complete(SUMMARY_PROMPT, f"project | rag | next milestone | date\n{table}", max_tokens=200).text.strip()
    answer = f"{len(rows)} projects: {counts['red']} red, {counts['amber']} amber, {counts['green']} green. {summary}"

    review_id = None
    if flags:
        review_id = ctx.queue({"summary": f"portfolio from {inp.files}", "flags": flags},
                              reason="updates to confirm: " + ", ".join(flags))
    ctx.audit.append("ai", "portfolio_built", NAME, review_id, {"files": len(rows), "red": red})
    return Output(answer=answer, value=red, rows=rows, chart=chart, flags=flags, review_id=review_id)


# MOCK MODEL: extraction prompts go to extract's rule-based mock; the summary is built from the table it is given
# SOURCE: NEW (kit)
def mock_reply(system: str, user: str) -> str:
    if "Document type:" in user:
        return extract.mock_reply(system, user)
    reds = [(m.group(1), m.group(2)) for m in re.finditer(r"^(.+?) \| red \| (.+?) \|", user, re.M)]
    if not reds:
        return "No project is red this week."
    named = "; ".join(f"{p} (next: {n})" for p, n in reds)
    return f"Needs attention: {named}. Amber projects are holding but have moved dates."

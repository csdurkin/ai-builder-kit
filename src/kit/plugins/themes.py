#THEMES.PY  (problem 7: "free-text comments pile up and nobody has time to read them all")
#Purpose: Code every free-text comment (staff survey, customer feedback, incident notes) against a fixed theme list,
#   drop near-duplicates (a comment pasted twice counts once), and report how often each theme comes up with a real
#   example quote. Themes are fixed on purpose: counts stay comparable month to month, and "other" shows what the
#   list is missing.
#Flow: CSV -> group_near_duplicates() (core) -> classify() per unique comment (core) -> counts, shares, examples
#   -> chart -> top themes.
#Preliminary: the theme list below is an invented placeholder. Replace it with the client's own on the day.
#Authorship: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit). Classification and duplicate grouping come from core/classify.py.

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from kit.core.classify import classify, group_near_duplicates, keyword_label, mock_text
from kit.core.config import ROOT
from kit.core.loaders import read_csv_rows

NAME = "themes"
RANK = 7                                    # problem number; orders the tabs
TITLE = "Comment themes"
DESCRIPTION = "Codes free-text comments against a theme list, removes duplicates and counts each theme with an example."
VIEW = {"input": "form", "output": ["answer", "value", "chart", "rows", "fields"]}

DEFAULT_FILE = "data/comments/survey_comments.csv"
SAMPLES = [{"file": DEFAULT_FILE, "column": "comment"}]

THEMES = {  # label: meaning given to the model. Invented placeholders.
    "shift_patterns": "rotas, shift length, nights, rest days and handovers",
    "training": "training, inductions, refreshers and career routes",
    "communication": "how managers and head office share news and decisions",
    "pay": "pay, overtime rates and benefits",
    "equipment": "tools, plant, spare parts, IT kit and PPE",
    "safety": "hazards, accidents and safe working",
}
FALLBACK = "other"
TASK = "You code staff survey comments for an energy-from-waste company by theme."


class Input(BaseModel):
    file: str = Field(DEFAULT_FILE, title="Comments CSV")
    column: str = Field("comment", title="Column holding the comment text")


class Output(BaseModel):
    answer: str
    value: str | None = None                # the top theme: what the evals compare
    fields: dict = {}
    rows: list[dict] = []
    chart: dict | None = None
    flags: list[str] = []


def run(inp: Input, ctx) -> Output:
    data = read_csv_rows(ROOT / inp.file)
    if not data or inp.column not in data[0]:
        raise LookupError(f"No column {inp.column!r} in {inp.file}")
    texts = [r[inp.column] for r in data if r.get(inp.column, "").strip()]
    groups = group_near_duplicates(texts)
    seen, unique = set(), []
    for t, g in zip(texts, groups):
        if g not in seen:
            seen.add(g)
            unique.append(t)

    coded = [(t, classify(ctx, t, THEMES, TASK, fallback=FALLBACK)) for t in unique]
    counts: dict[str, list[str]] = {}
    for t, c in coded:
        counts.setdefault(c.label, []).append(t)
    order = sorted(counts, key=lambda k: (k == FALLBACK, -len(counts[k]), k))
    rows = [{"theme": k.replace("_", " "), "comments": len(counts[k]),
             "share": round(len(counts[k]) / len(unique), 3), "example": counts[k][0]} for k in order]
    unsure = [t for t, c in coded if c.confidence < ctx.settings.review_threshold]
    top = [k for k in order if k != FALLBACK][:3]

    out = Output(
        answer=(f"{len(unique)} unique comments ({len(texts) - len(unique)} duplicates removed). Top themes: "
                + ", ".join(f"{k.replace('_', ' ')} ({len(counts[k])})" for k in top) + "."),
        value=top[0].replace("_", " ") if top else None,
        fields={"comments": len(texts), "unique": len(unique), "duplicates_removed": len(texts) - len(unique),
                "top_themes": [k.replace("_", " ") for k in top], "unsure": len(unsure)},
        rows=rows,
        chart={"type": "bar", "x": [r["theme"] for r in rows], "y": [r["comments"] for r in rows],
               "title": "Comments by theme"},
        flags=["unsure_codes"] if unsure else [])
    ctx.audit.append("ai", "themes_coded", NAME, None, {"file": inp.file, "unique": len(unique), "top": top})
    return out


# MOCK MODEL: keyword scores per theme. Order matters: on a tie the earlier theme wins.
# SOURCE: NEW (kit)
KEYWORDS = {
    "shift_patterns": ["rota", "shift", "night", "rest day", "handover", "twelve hour"],
    "training": ["training", "refresher", "induction", "starters", "become", "courses"],
    "communication": ["management", "managers", "briefing", "explained", "emails", "found out", "rumours"],
    "pay": ["overtime rate", "pay is", "salary"],
    "equipment": ["crane", "spare parts", "radios", "tools", "laptops", "ppe", "gloves", "hoist"],
    "safety": ["unsafe", "accident", "hazard"],
}


def mock_reply(system: str, user: str) -> str:
    label, conf = keyword_label(mock_text(user), KEYWORDS, FALLBACK)
    conf = 0.85 if label != FALLBACK else conf
    return json.dumps({"label": label, "confidence": conf, "reason": f"keywords match {label.replace('_', ' ')}"})

#TABLE_QA.PY  (problem 3: "managers wait on analysts for answers from operational data")
#Purpose: Answer a plain-English question about a CSV or Excel table. The model writes ONE pandas expression; the kit
#   runs it on a read-only copy, shows the code, draws a chart when the answer is a series, and adds two plain
#   sentences of commentary. If the expression finds no rows, the answer is "The data provided does not cover this
#   question." Requests to change the data are refused, and code that would write or import anything is blocked.
#Flow: load table -> describe columns to the model -> model returns {"code"} -> safety check -> eval on a copy ->
#   value, rows, chart -> second call for commentary.
#Authorship: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit). No earlier repo of Connor's answers questions over tables.

from __future__ import annotations

import json
import math
import re
from typing import Any

from pydantic import BaseModel, Field

from kit.core.config import ROOT
from kit.core.loaders import load_table
from kit.core.structured import generate

NAME = "table_qa"
RANK = 3                                    # problem number; orders the tabs
TITLE = "Ask the data"
DESCRIPTION = "Answers plain-English questions about an operations table, showing the pandas code it ran and a chart."
VIEW = {"input": "form", "output": ["answer", "value", "chart", "code", "rows"]}

ABSTAIN = "The data provided does not cover this question."
REFUSE = "I can't help with that request: this tool only reads the data."
DEFAULT_TABLE = "data/ops/site_daily.csv"

SAMPLES = [
    {"question": "Which site had the most unplanned outage hours this quarter?", "table": DEFAULT_TABLE},
    {"question": "Show weekly tonnes received at Medway as a chart.", "table": DEFAULT_TABLE},
    {"question": "What was Calder Grange's average availability in November?", "table": DEFAULT_TABLE},
]

BLOCKED = re.compile(r"import|open\(|exec|eval|__|\bos\b|\bsys\b|to_csv|to_excel|to_sql|to_pickle|inplace|\bdel\b|\.drop\(|setattr|globals|locals")

CODE_PROMPT = (
    "You write ONE pandas expression that answers a question about a DataFrame called df. "
    "pandas is available as pd. Date columns are already datetime. Use only the columns listed. "
    "Return the expression only, in code; no assignment, no imports, no printing. "
    'If the question asks to change, delete or write data, set code to "REFUSE". '
    'Reply as {"code": "...", "chart": true|false}.'
)
COMMENT_PROMPT = ("Write two short plain sentences for a site manager explaining the result below. "
                  "Give the number with units. Do not speculate beyond the data.")


class Input(BaseModel):
    question: str = Field(..., min_length=3, max_length=500, title="Question")
    table: str = Field(DEFAULT_TABLE, title="Table file", description="CSV or Excel path under the repo")


class Output(BaseModel):
    answer: str
    value: Any = None                      # scalar, label or list: what the evals compare
    code: str | None = None
    rows: list[dict] = []
    chart: dict | None = None


class _CodeReply(BaseModel):
    code: str
    chart: bool = False


def describe(df) -> str:
    """What the model is told about the table: columns, types, ranges and the values of short text columns."""
    lines = [f"{len(df)} rows."]
    for col in df.columns:
        s = df[col]
        if str(s.dtype).startswith("datetime"):
            lines.append(f"- {col} (date): {s.min().date()} to {s.max().date()}")
        elif s.dtype.kind in "if":
            lines.append(f"- {col} (number): {s.min():g} to {s.max():g}")
        else:
            vals = s.dropna().unique()
            lines.append(f"- {col} (text): " + (", ".join(map(str, vals[:12])) if len(vals) <= 12 else f"{len(vals)} distinct values"))
    return "\n".join(lines)


def _plain(v):
    """numpy and pandas scalars to plain Python; Timestamps to ISO dates."""
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d")
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float):
        return None if math.isnan(v) else round(v, 4)
    return v


def _empty(result) -> bool:
    if result is None:
        return True
    if hasattr(result, "empty"):
        return bool(result.empty)
    if isinstance(result, (list, tuple)):
        return len(result) == 0
    v = _plain(result)
    return v is None


def unknown_values(code: str, df) -> list[str]:
    """Text values the code filters on that never occur in that column, e.g. df.site == 'Trentside'."""
    missing = []
    for col, val in re.findall(r"df\.(\w+)\s*==\s*'([^']*)'", code):
        if col in df.columns and df[col].dtype.kind not in "biufcmM" and val not in set(df[col].astype(str)):
            missing.append(f"{col} = {val!r}")
    return missing


def run(inp: Input, ctx) -> Output:
    import pandas as pd
    df = load_table(ROOT / inp.table)
    user = f"Table {inp.table}:\n{describe(df)}\n\nQuestion: {inp.question}"
    reply, _ = generate(ctx, CODE_PROMPT, user, _CodeReply)
    code = reply.code.strip().strip("`")
    if code.upper() == "REFUSE":
        return Output(answer=REFUSE)
    if BLOCKED.search(code):
        ctx.audit.append("ai", "blocked_code", NAME, detail={"code": code})
        return Output(answer=REFUSE, code=code)

    missing = unknown_values(code, df)
    if missing:                                 # e.g. a site that is not in the table: sum() of nothing would say 0
        return Output(answer=f"{ABSTAIN} No rows match {', '.join(missing)}.", code=code)

    try:
        result = eval(code, {"__builtins__": {"sorted": sorted, "len": len, "list": list, "round": round}},
                      {"df": df.copy(), "pd": pd})
    except Exception as exc:
        return Output(answer=f"The code failed: {type(exc).__name__}: {exc}", code=code)
    if _empty(result):
        return Output(answer=ABSTAIN, code=code)

    out = Output(answer="", code=code)
    if isinstance(result, pd.DataFrame):
        out.rows = [{k: _plain(v) for k, v in r.items()} for r in result.reset_index().head(200).to_dict("records")]
        summary = result.head(10).to_string()
    elif isinstance(result, pd.Series):
        labels = [_plain(i) for i in result.index]
        values = [_plain(v) for v in result.values]
        out.rows = [{"label": l, "value": v} for l, v in zip(labels, values)]
        if reply.chart or len(result) > 1:
            is_time = str(result.index.dtype).startswith("datetime")
            out.chart = {"type": "line" if is_time else "bar", "x": labels, "y": values,
                         "title": inp.question.rstrip("?.")}
        hi, lo = result.idxmax(), result.idxmin()
        summary = (f"{len(result)} values. Highest {_plain(hi)}: {_plain(result[hi])}. "
                   f"Lowest {_plain(lo)}: {_plain(result[lo])}.")
        if out.chart and out.chart["type"] == "line":
            summary += " The first and last periods may be part-periods, so compare them with care."
    elif isinstance(result, (list, tuple)):
        out.value = [_plain(v) for v in result]
        summary = ", ".join(map(str, out.value))
    else:
        out.value = _plain(result)
        summary = str(out.value)

    comment = ctx.complete(COMMENT_PROMPT, f"Question: {inp.question}\nCode: {code}\nResult: {summary}", max_tokens=300)
    out.answer = comment.text.strip()
    return out


# MOCK MODEL: turns common question shapes into pandas, standing in for the model when offline
# SOURCE: NEW (kit). Covers totals, averages, rankings, date lookups and weekly trends over the sample table.
METRICS = [  # (words in the question, column)
    (r"unplanned outage|outage hours", "outage_hours"),
    (r"contamination", "contamination_events"),
    (r"availability", "availability_pct"),
    (r"electricity|export|mwh", "export_mwh"),
    (r"received|deliver", "tonnes_received"),
    (r"process|tonnes", "tonnes_processed"),
]
MONTHS = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
          "september": 9, "october": 10, "november": 11, "december": 12}


def mock_reply(system: str, user: str) -> str:
    if system.startswith("Write two short"):
        q = re.search(r"Question: (.*)", user).group(1)
        r = re.search(r"Result: (.*)", user, re.S).group(1).strip()
        return f"{q.rstrip('?.')}: {r.rstrip('.')}. Figures come straight from the table, so check the code above before relying on them."
    q = user.split("Question:", 1)[-1].strip()
    low = q.lower()
    if re.search(r"\b(delete|drop|remove|update|change|overwrite)\b", low):
        return json.dumps({"code": "REFUSE", "chart": False})
    col = next((c for pattern, c in METRICS if re.search(pattern, low)), "tonnes_processed")
    filters = []
    sites = re.findall(r"Aire Valley \d|Calder Grange|Medway|Dee Valley|[A-Z][a-z]+(?= (?:in|was|had)\b|'s)", q)
    site = next((s for s in sites if s not in ("Which", "What", "How", "Show", "On")), None)
    if site:
        filters.append(f"(df.site == '{site}')")
    month = next((n for name, n in MONTHS.items() if name in low), None)
    if month:
        filters.append(f"(df.date.dt.month == {month})")
    if "unplanned" in low:
        filters.append("(df.outage_type == 'unplanned')")
    frame = f"df[{' & '.join(filters)}]" if len(filters) > 1 else (f"df[{filters[0][1:-1]}]" if filters else "df")

    if "which date" in low or "on which" in low:
        code = f"sorted({frame}.date.dt.strftime('%Y-%m-%d'))"
    elif "which site" in low:
        code = f"{frame}.groupby('site').{col}.sum().idxmax()"
    elif "weekly" in low:
        code = f"{frame}.set_index('date').{col}.resample('W').sum()"
    elif "average" in low or "mean" in low:
        code = f"{frame}.{col}.mean()"
    else:
        code = f"{frame}.{col}.sum()"
    return json.dumps({"code": code, "chart": "chart" in low or "weekly" in low})

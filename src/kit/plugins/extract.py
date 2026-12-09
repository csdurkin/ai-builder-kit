#EXTRACT.PY  (problem 2: "someone re-types data from documents into spreadsheets"; problem 5: "one view of project updates")
#Purpose: Read an untidy document (waste transfer note, invoice, incident email, project status update) and fill a
#   fixed set of fields. Every field gets a confidence; rule checks run on the result; anything doubtful is flagged and
#   sent to the review queue. A glob such as data/extract/status_*.txt processes several files into one table, and
#   export=true writes that table to Excel.
#Flow: read file (any loader format) -> model returns {"fields", "confidence"} as JSON -> normalise (dates, EWC code,
#   site names) -> validate against the schema's Pydantic model -> rule checks -> flags -> review queue -> optional Excel.
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

import glob
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from kit.core.config import ROOT
from kit.core.loaders import read_text
from kit.core.structured import flag_fields, generate

NAME = "extract"
RANK = 2                                    # problem number; orders the tabs
TITLE = "Extract fields"
DESCRIPTION = "Turns waste notes, invoices, incident emails and project updates into checked fields, flagging anything a person should confirm."
VIEW = {"input": "form", "output": ["fields", "flags", "rows", "answer"]}

SAMPLES = [
    {"file": "data/extract/wtn_002.txt", "schema": "waste_transfer_note"},
    {"file": "data/extract/inv_002.txt", "schema": "invoice"},
    {"file": "data/extract/status_*.txt", "schema": "project_status", "export": True},
]

SITES = ["Aire Valley 1", "Aire Valley 2", "Calder Grange", "Medway", "Dee Valley", "Trentside"]
SITE_ALIASES = {"av1": "Aire Valley 1", "av2": "Aire Valley 2", "cg": "Calder Grange"}


# SCHEMAS
# SOURCE: PATTERN FROM csdurkin/WebProgramming_NodeExpressMongo_GraphQLRedis_ResearchPlatform@38278f1 (team project;
#         Connor led the backend) backend/graphQl/typeDefs.js: type Application lines 193-202 (typed record with a status
#         enum) and enum UpdateSubject lines 250-264 (kinds of project update)
# CHANGES: Pydantic models for EfW paperwork; update_type keeps five of the UpdateSubject values
UPDATE_TYPES = ("MILESTONE_REACHED", "PROGRESS_REPORT", "DEADLINE_UPDATE", "ISSUE_REPORTED", "FUNDING_UPDATE")


class WasteTransferNote(BaseModel):
    note_id: str | None = None
    date: str | None = Field(None, description="ISO date YYYY-MM-DD")
    carrier: str | None = None
    ewc_code: str | None = Field(None, description='European Waste Catalogue code, format "20 03 01"')
    description: str | None = None
    tonnes: float | None = None
    origin: str | None = None
    destination_site: str | None = Field(None, description=f"One of {SITES}")


class Invoice(BaseModel):
    invoice_no: str | None = None
    supplier: str | None = None
    invoice_date: str | None = Field(None, description="ISO date YYYY-MM-DD")
    po_number: str | None = None
    net_gbp: float | None = None
    vat_gbp: float | None = None
    total_gbp: float | None = None


class Incident(BaseModel):
    date: str | None = Field(None, description="ISO date of the incident")
    site: str | None = Field(None, description=f"One of {SITES}")
    category: Literal["near_miss", "first_aid", "lost_time", "environmental", "property"] | None = None
    severity: Literal["low", "medium", "high"] | None = None
    injury: bool | None = None
    riddor_reportable: bool | None = None
    summary: str | None = None


class ProjectStatus(BaseModel):
    project: str | None = None
    site: str | None = None
    rag: Literal["green", "amber", "red"] | None = None
    update_type: Literal[UPDATE_TYPES] | None = None  # type: ignore[valid-type]
    next_milestone: str | None = None
    milestone_date: str | None = Field(None, description="ISO date of the next milestone, if stated")
    top_risk: str | None = None


SCHEMAS: dict[str, type[BaseModel]] = {"waste_transfer_note": WasteTransferNote, "invoice": Invoice,
                                       "incident": Incident, "project_status": ProjectStatus}
REQUIRED = {  # a missing value here is flagged; other fields may be empty
    "waste_transfer_note": ["note_id", "date", "carrier", "ewc_code", "tonnes", "destination_site"],
    "invoice": ["invoice_no", "supplier", "invoice_date", "net_gbp", "vat_gbp", "total_gbp"],
    "incident": ["date", "site", "category", "severity", "injury"],
    "project_status": ["project", "rag", "update_type", "next_milestone"],
}


class Input(BaseModel):
    model_config = ConfigDict(populate_by_name=True)       # "schema" in JSON, schema_name in Python (BaseModel owns .schema)
    file: str | None = Field(None, title="File or glob", description="Path under the repo, e.g. data/extract/wtn_001.txt or data/extract/status_*.txt")
    text: str | None = Field(None, title="Or paste text")
    schema_name: Literal["waste_transfer_note", "invoice", "incident", "project_status"] = Field(..., alias="schema", title="Document type")
    export: bool = Field(False, title="Also write an Excel file")


class Output(BaseModel):
    fields: dict | None = None              # one document
    confidence: dict = {}
    flags: list[str] = []
    rows: list[dict] = []                   # several documents (one row each, with a "flags" column)
    answer: str | None = None               # short summary line, e.g. where the Excel file went
    review_id: str | None = None


class _ModelReply(BaseModel):
    fields: dict
    confidence: dict = {}


SYSTEM_PROMPT = (
    "You extract fields from one business document for an energy-from-waste company. "
    "Use only what the document says. Use null for anything not stated; never guess. "
    "Dates as YYYY-MM-DD (UK documents write day first). Money as plain numbers. "
    f"Site names must be one of {SITES}; AV1 and AV2 mean Aire Valley 1 and 2. "
    "Give a confidence from 0 to 1 for every field: 0.95 when the document states it plainly, 0.6 or less when you "
    "inferred it or the text is ambiguous. "
    'Reply as {"fields": {...}, "confidence": {...}} with the field names given.'
)


# NORMALISE AND CHECK
# SOURCE: PATTERN FROM csdurkin/WebProgramming_NodeExpressMongo_GraphQLRedis_ResearchPlatform@38278f1 (team project)
#         backend/graphQl/helpers.js, checkArg() line 6 and checkDate() line 174; and
#         csdurkin/WebProgramming_NodeExpressMongo_ApartmentHunter@b043614 (team project) helper.js isValid* lines 6-92
#         (one small validator per field type, each returning a clear reason)
# CHANGES: Python; validators normalise where they safely can (dates, EWC spacing, site aliases) and otherwise flag
def _iso(value):
    if value in (None, ""):
        return None
    import pandas as pd
    s = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", str(value))
    s = re.sub(r"^(mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)[a-z]*\.?\s+", "", s.strip(), flags=re.I)
    d = pd.to_datetime(s, dayfirst=not re.match(r"\d{4}-", s), errors="coerce")
    return None if pd.isna(d) else d.date().isoformat()


def _site(value):
    if not value:
        return None
    v = str(value).lower()
    for alias, name in SITE_ALIASES.items():
        if re.search(rf"\b{alias}\b", v):
            return name
    for name in sorted(SITES, key=len, reverse=True):
        if name.lower() in v:
            return name
    return str(value)


def normalise(schema: str, fields: dict) -> dict:
    f = dict(fields)
    for key in ("date", "invoice_date", "milestone_date"):
        if key in f:
            f[key] = _iso(f[key])
    if f.get("ewc_code"):
        digits = re.sub(r"\D", "", str(f["ewc_code"]))
        f["ewc_code"] = f"{digits[:2]} {digits[2:4]} {digits[4:6]}" if len(digits) == 6 else f["ewc_code"]
    for key in ("destination_site", "site"):
        if key in f:
            f[key] = _site(f[key])
    return f


def rule_flags(schema: str, f: dict) -> list[str]:
    flags = [k for k in REQUIRED[schema] if f.get(k) in (None, "")]
    if f.get("ewc_code") and not re.fullmatch(r"\d\d \d\d \d\d", str(f["ewc_code"])):
        flags.append("ewc_code")
    if f.get("tonnes") is not None and not 0 < float(f["tonnes"]) <= 40:
        flags.append("tonnes")                                      # a single load is never over 40 t
    if schema == "invoice" and None not in (f.get("net_gbp"), f.get("vat_gbp"), f.get("total_gbp")):
        if abs(f["net_gbp"] + f["vat_gbp"] - f["total_gbp"]) > 0.01:
            flags.append("total_gbp")                               # net + VAT must equal total
    for key in ("destination_site", "site"):
        if f.get(key) and f[key] not in SITES and schema != "project_status":
            flags.append(key)
    return flags


def extract_one(text: str, schema: str, ctx) -> tuple[dict, dict, list[str]]:
    model = SCHEMAS[schema]
    names = list(model.model_fields)
    user = f"Document type: {schema}\nFields: {names}\n\nDocument:\n{text}"
    reply, _ = generate(ctx, SYSTEM_PROMPT, user, _ModelReply)
    fields = normalise(schema, {k: reply.fields.get(k) for k in names})
    fields = model.model_validate(fields).model_dump()             # types and allowed values enforced here
    conf = {k: reply.confidence.get(k) for k in names if fields.get(k) is not None}
    flags = sorted(set(rule_flags(schema, fields)) | set(flag_fields(conf, ctx.settings.review_threshold)))
    return fields, conf, flags


def run(inp: Input, ctx) -> Output:
    if inp.text:
        docs = [("pasted text", inp.text)]
    elif inp.file:
        paths = sorted(glob.glob(str(ROOT / inp.file))) if any(ch in inp.file for ch in "*?[") else [str(ROOT / inp.file)]
        if not paths:
            raise LookupError(f"No file matches {inp.file}")
        docs = [(p.replace(str(ROOT) + "/", ""), read_text(p)) for p in paths]
    else:
        raise ValueError("Give a file path or paste text")

    results = [(name, *extract_one(text, inp.schema_name, ctx)) for name, text in docs]
    if len(results) == 1:
        name, fields, conf, flags = results[0]
        out = Output(fields=fields, confidence=conf, flags=flags)
    else:
        out = Output(rows=[{"source": n, **f, "flags": ", ".join(fl)} for n, f, _, fl in results],
                     flags=sorted({f"{n}:{x}" for n, _, _, fl in results for x in fl}))
        out.answer = f"{len(results)} documents extracted; {sum(bool(r[3]) for r in results)} need a person to check."

    if inp.export:
        import pandas as pd
        rows = out.rows or [{"source": results[0][0], **out.fields, "flags": ", ".join(out.flags)}]
        path = ctx.settings.results_dir / "exports" / f"{inp.schema_name}.xlsx"
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_excel(path, index=False)
        out.answer = (out.answer + " " if out.answer else "") + f"Excel written to {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}."
    if out.flags:
        out.review_id = ctx.queue({"summary": f"{inp.schema_name} from {inp.file or 'pasted text'}",
                                   "fields": out.fields or {}, "flags": out.flags}, reason="fields to confirm: " + ", ".join(out.flags))
    ctx.audit.append("ai", "extracted", NAME, out.review_id, {"schema": inp.schema_name, "docs": len(results), "flags": out.flags})
    return out


# MOCK MODEL: a rule-based reader standing in for the model when offline
# SOURCE: NEW (kit). Regular expressions per field; confidence 0.95 for a plain match, 0.6 for a loose one, and the
#         field is left out (null) when nothing matches, exactly as the prompt asks a real model to behave.
def _find(text, *patterns, flags=re.I):
    for i, p in enumerate(patterns):
        m = re.search(p, text, flags)
        if m:
            return m.group(1).strip(" .,:;-"), (0.95 if i == 0 else 0.75)
    return None, None


def _money(text, *labels):
    v, c = _find(text, *[rf"(?<![a-z]){l}\b[^£\n]*?£\s*([\d,]+\.?\d*)" for l in labels])
    return (float(v.replace(",", "")), c) if v else (None, None)


def mock_reply(system: str, user: str) -> str:
    schema = re.search(r"Document type: (\w+)", user).group(1)
    doc = user.split("Document:\n", 1)[-1]
    F, C = {}, {}

    def put(key, value, conf):
        if value is not None:
            F[key], C[key] = value, conf

    if schema == "waste_transfer_note":
        put("note_id", *_find(doc, r"(WTN-\d{4}-\d{2}-\d{4})"))
        put("date", *_find(doc, r"Date(?: of transfer)?:\s*([^\n]+)", r"\n([A-Z][a-z]+ \d{1,2}(?:st|nd|rd|th)? \w+ \d{4})"))
        put("carrier", *_find(doc, r"Carrier:\s*([^(\n]+)", r"haulier\s*-\s*([^\n]+)"))
        ewc, c = _find(doc, r"EWC code\s*(\d\d ?\d\d ?\d\d)", r"ewc\s*(\d{6})")
        put("ewc_code", ewc, c)
        t, c = _find(doc, r"Quantity:\s*([\d.]+)", r"Weight:\s*([\d.]+)", r"load\s*([\d.]+)\s*t")
        put("tonnes", float(t) if t else None, c)
        put("origin", *_find(doc, r"Collected from:\s*([^\n]+)", r"Origin:\s*([^\n]+)", r"from:\s*([^\n]+)"))
        put("destination_site", *_find(doc, r"Delivered to:\s*([^\n]+)", r"Destination:\s*([^\n]+)", r"\nto\s+([^\n]+)"))
        put("description", *_find(doc, r"Waste:\s*([^,\n]+)", r"Description:\s*([^,\n]+)", r"t\s+(residual waste)"))
    elif schema == "invoice":
        put("invoice_no", *_find(doc, r"(INV-\d+)"))
        put("supplier", *_find(doc, r"INV-\d+\s*\n([^,\n]+)", r"from ([^\n]+?)\s*\n"))
        put("invoice_date", *_find(doc, r"Invoice date:\s*([^\n]+)", r"Date\s+([\d/]+)"))
        put("po_number", *_find(doc, r"(PO-\d+)"))
        put("net_gbp", *_money(doc, "Net", "Subtotal"))
        put("vat_gbp", *_money(doc, "VAT"))
        put("total_gbp", *_money(doc, "Total due", "TOTAL"))
    elif schema == "incident":
        put("date", *_find(doc, r"\((\d{1,2}/\d{1,2})\)", r"Sent:\s*([^\n]+?\d{4})"))
        if F.get("date") and re.fullmatch(r"\d{1,2}/\d{1,2}", F["date"]):
            year = re.search(r"(20\d\d)", doc)
            F["date"] = f"{F['date']}/{year.group(1) if year else '2026'}"
        put("site", *_find(doc, r"Shift Manager,\s*([^\n]+)"))
        low = doc.lower()
        put("category", "first_aid" if "first aid" in low else "near_miss" if "near miss" in low else None, 0.9)
        put("severity", *_find(doc, r"\b(low|medium|high) severity"))
        if "severity" in F:
            F["severity"] = F["severity"].lower()
        put("injury", True if re.search(r"\b(cut|injur|hurt)", low) else None, 0.9)
        put("riddor_reportable", False if re.search(r"not riddor", low) else (True if "riddor" in low else None), 0.85)
        put("summary", *_find(doc, r"Subject:\s*([^\n]+)"))
    elif schema == "project_status":
        put("project", *_find(doc, r"Subject:\s*([^,:\n]+)", r"^\[[^\]]+\]\s*\n+([^,:\n]+)", flags=re.I | re.M))
        site, c = _find(doc, r"(Medway|Aire Valley \d|Calder Grange|Dee Valley|Trentside)")
        put("site", site, c)
        rag, c = _find(doc, r"(?:Status|RAG):\s*(green|amber|red)", r"\b(green|amber|red)\b")
        put("rag", rag.lower() if rag else None, c)
        low = doc.lower()
        kind = ("ISSUE_REPORTED" if re.search(r"failed|issue|did not", low) else
                "DEADLINE_UPDATE" if re.search(r"has moved|now expected|delayed", low) else
                "MILESTONE_REACHED" if re.search(r"hit .*milestone|milestone .*reached", low) else "PROGRESS_REPORT")
        put("update_type", kind, 0.85)
        put("next_milestone", *_find(doc, r"Next milestone:\s*([^.\n]+)", r"Next:\s*([^,\n]+?)(?:,| due)"))
        put("milestone_date", *_find(doc, r"completion now expected (\d{1,2} \w+ \d{4})", r"due (\d{1,2} \w+ \d{4})"))
        put("top_risk", *_find(doc, r"Main risk:\s*([^.\n]+)", r"risk remains ([^.\n]+)", r"worries me most is (?:the )?([^,\n]+?)(?: itself|,|\.)"))
    return json.dumps({"fields": F, "confidence": C})

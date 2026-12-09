#TRIAGE.PY  (problem 6: "a shared inbox is swamped and requests sit unanswered")
#Purpose: Read each message in a shared inbox, give it a category, route it to the team that owns that category, and
#   escalate safety reports at once. Near-duplicate messages (chasers, resends) are grouped so one answer covers them.
#   A message the model is unsure about goes to the review queue instead of a team.
#Flow: one message, or a CSV of messages -> classify() per message (core) -> routing table -> safety rule (keywords,
#   never left to the model) -> near-duplicate groups (core) -> review queue below the confidence threshold.
#Preliminary: categories, routes and safety words below are invented placeholders. Replace with the real inbox's.
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field

from kit.core.classify import classify, group_near_duplicates, keyword_label, mock_text
from kit.core.config import ROOT
from kit.core.loaders import read_csv_rows

NAME = "triage"
RANK = 6                                    # problem number; orders the tabs
TITLE = "Triage the inbox"
DESCRIPTION = "Sorts shared-inbox messages by category, routes each to the owning team and escalates safety reports."
VIEW = {"input": "form", "output": ["answer", "label", "fields", "flags", "chart", "rows"]}

SAMPLES = [
    {"message": "Smoke seen in the waste bunker at Aire Valley 2, fire alarm activated."},
    {"message": "Our invoice INV-20417 is 30 days overdue, please confirm the payment date."},
    {"file": "data/inbox/inbox.csv"},
]


# CATEGORIES AND ROUTES
# SOURCE: PATTERN FROM csdurkin/WebProgramming_NodeExpressMongo_ApartmentHunter@b043614 (team project)
#         routes/moderator_routes.js accept route lines 17-34; data/users.js getAllPendingReports() line 911,
#         updateReportStatus() line 1056 (incoming reports wait in one list until the owner acts on each)
# CHANGES: Python; the category decides the owning team; unsure items go to the shared review queue
CATEGORIES = {  # label: (meaning given to the model, route). Invented placeholders.
    "hse_incident": ("a fire, injury, spill, near miss or other safety event", "Site HSE lead"),
    "carrier_booking": ("deliveries, collections, bookings and weighbridge tickets", "Weighbridge and bookings"),
    "accounts_payable": ("supplier invoices and payments owed", "Accounts payable"),
    "procurement": ("supplier prices, quotes and contracts", "Procurement"),
    "it_support": ("logins, passwords, laptops and systems", "IT service desk"),
    "hr_payroll": ("leave, pay, payslips and HR policy questions", "HR and payroll"),
    "compliance": ("regulators, permits, audits and information requests", "Environment and compliance"),
    "community": ("complaints or questions from neighbours and the public", "Community relations"),
}
FALLBACK = "other"
FALLBACK_ROUTE = "Inbox owner (no team)"
SAFETY_WORDS = r"\b(fire|smoke|injur\w*|hurt|slipped|spill\w*|explosion|collapsed?|near miss|evacuat\w*)\b"
TASK = "You triage messages sent to the shared operations inbox of an energy-from-waste company."


class Input(BaseModel):
    message: str | None = Field(None, title="Message", description="Paste one message (subject and body)")
    file: str | None = Field(None, title="Or an inbox CSV", description="Columns id, from, subject, body; e.g. data/inbox/inbox.csv")


class Output(BaseModel):
    answer: str
    label: str | None = None                # one message: its category
    fields: dict = {}
    confidence: dict = {}
    flags: list[str] = []
    rows: list[dict] = []
    chart: dict | None = None
    review_id: str | None = None


def triage_one(text: str, ctx) -> dict:
    meanings = {k: v[0] for k, v in CATEGORIES.items()}
    got = classify(ctx, text, meanings, TASK, fallback=FALLBACK)
    escalate = bool(re.search(SAFETY_WORDS, text, re.I))
    label = "hse_incident" if escalate else got.label          # the safety rule wins over the model
    return {"category": label, "route": CATEGORIES.get(label, (None, FALLBACK_ROUTE))[1],
            "urgency": "high" if escalate else "normal", "escalate": escalate,
            "confidence": 1.0 if escalate else got.confidence, "reason": got.reason}


def run(inp: Input, ctx) -> Output:
    threshold = ctx.settings.review_threshold
    if inp.message:
        r = triage_one(inp.message, ctx)
        flags = ["category"] if r["confidence"] < threshold else []
        out = Output(answer=("ESCALATE NOW. " if r["escalate"] else "") + f"Route to {r['route']}. {r['reason'] or ''}".strip(),
                     label=r["category"], confidence={"category": r["confidence"]}, flags=flags,
                     fields={k: r[k] for k in ("category", "route", "urgency", "escalate")})
        if flags:
            out.review_id = ctx.queue({"summary": inp.message[:120], "fields": out.fields}, reason="category unsure")
        ctx.audit.append("ai", "triaged", NAME, out.review_id, out.fields)
        return out

    if not inp.file:
        raise ValueError("Paste a message or give an inbox CSV")
    msgs = read_csv_rows(ROOT / inp.file)
    texts = [f"{m.get('subject', '')}\n{m.get('body', '')}" for m in msgs]
    groups = group_near_duplicates(texts)
    rows = []
    for m, text, g in zip(msgs, texts, groups):
        r = triage_one(text, ctx)
        rows.append({"id": m.get("id"), "subject": m.get("subject"), "category": r["category"], "route": r["route"],
                     "urgency": r["urgency"], "confidence": r["confidence"], "group": g})
    rows.sort(key=lambda r: (r["urgency"] != "high", r["route"], r["id"]))

    escalated = sorted(r["id"] for r in rows if r["urgency"] == "high")
    by_group: dict[int, list[str]] = {}
    for r in rows:
        by_group.setdefault(r["group"], []).append(r["id"])
    duplicates = sorted(sorted(ids) for ids in by_group.values() if len(ids) > 1)
    unsure = sorted(r["id"] for r in rows if r["confidence"] < threshold)
    routes = sorted({r["route"] for r in rows})
    chart = {"type": "bar", "x": routes, "y": [sum(r["route"] == x for r in rows) for x in routes],
             "title": "Messages by team"}
    out = Output(answer=f"{len(rows)} messages: {len(escalated)} escalated, {len(duplicates)} duplicate group(s), "
                        f"{len(unsure)} for a person to check.",
                 fields={"messages": len(rows), "escalated": escalated, "duplicates": duplicates, "unsure": unsure},
                 flags=[f"{i}:category" for i in unsure], rows=rows, chart=chart)
    if unsure:
        out.review_id = ctx.queue({"summary": f"inbox {inp.file}", "unsure": unsure}, reason="categories unsure: " + ", ".join(unsure))
    ctx.audit.append("ai", "triaged_batch", NAME, out.review_id, {"messages": len(rows), "escalated": escalated})
    return out


# MOCK MODEL: keyword scores per category
# SOURCE: NEW (kit)
KEYWORDS = {
    "hse_incident": ["fire", "smoke", "injur", "spill", "near miss"],
    "carrier_booking": ["booking", "rebook", "collection", "deliver", "weighbridge", "lorry", "load"],
    "accounts_payable": ["invoice", "overdue", "payment"],
    "procurement": ["price list", "prices", "quote", "contract"],
    "it_support": ["log in", "login", "password", "laptop", "sap", "account is locked"],
    "hr_payroll": ["leave", "holiday", "payslip", "overtime", "carry over"],
    "compliance": ["foi", "freedom of information", "permit", "audit", "environment agency"],
    "community": ["noise", "complaint", "woke", "smell"],
}


def mock_reply(system: str, user: str) -> str:
    label, conf = keyword_label(mock_text(user), KEYWORDS, FALLBACK)
    return json.dumps({"label": label, "confidence": conf, "reason": f"keywords match {label.replace('_', ' ')}"})

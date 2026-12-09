#WORKFLOW.PY  (problem 4: "a manual process runs on email, paper and spreadsheets")
#Purpose: Digitise one approval process end to end, using a purchase request as the example. A request arrives as a
#   form or as pasted text (an email, a scanned form, a note); the kit reads it into fixed fields, checks it against
#   the rules, and either returns it to the requester with reasons or routes it to the right approver. The approver
#   decides in the review queue; the request's status and every step are kept in the audit log.
#Flow: text -> model fills Request fields (or the form fills them) -> normalise -> rule checks -> RETURNED with reasons,
#   or PENDING with the approver set by amount -> review queue -> on_decision() sets APPROVED or REJECTED.
#Preliminary: the limits and checks below are invented placeholders. Replace them with the real process on the day.
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from kit.core.config import ROOT
from kit.core.loaders import read_text
from kit.core.structured import generate
from kit.plugins.extract import SITES, _iso, _site

NAME = "workflow"
RANK = 4                                    # problem number; orders the tabs
TITLE = "Digitise a process"
DESCRIPTION = "Reads a purchase request from a form, email or scanned note, checks it and routes it to the right approver."
VIEW = {"input": "form", "output": ["answer", "label", "fields", "flags"]}

SAMPLES = [
    {"file": "data/workflow/form_001.txt"},
    {"file": "data/workflow/form_002.txt"},
    {"file": "data/workflow/form_003.txt"},
]

CATEGORIES = ("parts", "ppe", "equipment", "services", "other")


# STATUSES AND ROUTING
# SOURCE: PATTERN FROM csdurkin/WebProgramming_NodeExpressMongo_GraphQLRedis_ResearchPlatform@38278f1 (team project)
#         backend/graphQl/helpers.js, checkApplicationStatus(), lines 276-295 (a fixed set of statuses; anything else
#         is refused with a clear message)
# CHANGES: Python tuple; RETURNED added for incomplete requests; WAITLISTED dropped
STATUSES = ("RETURNED", "PENDING", "APPROVED", "REJECTED", "WITHDRAWN")

# SOURCE: PATTERN FROM csdurkin/WebProgramming_NodeExpressMongo_AuthenticationApp@b7d10d1
#         app.js, middleware lines 40-75 (the user's role decides where the request goes: admin or user)
# CHANGES: the amount decides the approver role; one table, first matching limit wins
APPROVAL_LIMITS = [  # (up to £, approver role). Invented placeholders.
    (500, "Site supervisor"),
    (5_000, "Site manager"),
    (25_000, "Operations director"),
    (float("inf"), "Finance director"),
]
QUOTE_OVER_GBP = 1_000          # a written quote is needed above this amount
REQUIRED = ("requester", "site", "item", "amount_gbp", "reason")


class Request(BaseModel):
    requester: str | None = None
    site: str | None = None
    item: str | None = None
    category: Literal[CATEGORIES] | None = None  # type: ignore[valid-type]
    amount_gbp: float | None = Field(None, description="Amount excluding VAT, as a number")
    supplier: str | None = None
    quote_ref: str | None = None
    needed_by: str | None = Field(None, description="ISO date, if stated")
    reason: str | None = None


class Input(BaseModel):
    file: str | None = Field(None, title="Request file", description="e.g. data/workflow/form_001.txt")
    text: str | None = Field(None, title="Or paste the request (email, note or form text)")
    requester: str | None = Field(None, title="Or fill in: requester")
    site: str | None = Field(None, title="Site")
    item: str | None = Field(None, title="Item")
    amount_gbp: float | None = Field(None, title="Amount (£, excl. VAT)")
    quote_ref: str | None = Field(None, title="Quote reference")
    reason: str | None = Field(None, title="Reason")


class Output(BaseModel):
    answer: str
    label: str                              # the status
    fields: dict = {}
    flags: list[str] = []
    review_id: str | None = None


SYSTEM_PROMPT = (
    "You read one purchase request for an energy-from-waste company and fill the fields given. "
    "Use only what the request says; use null when a field is not stated. Amounts as plain numbers in pounds. "
    f"Category is one of {list(CATEGORIES)}. Site is one of {SITES}; AV1 and AV2 mean Aire Valley 1 and 2."
)


def approver_for(amount: float) -> str:
    return next(role for limit, role in APPROVAL_LIMITS if amount <= limit)


def check(req: dict) -> list[str]:
    """Rule checks; each flag names a field or a rule, so the requester knows what to fix."""
    flags = [k for k in REQUIRED if req.get(k) in (None, "")]
    if req.get("site") and req["site"] not in SITES:
        flags.append("site")
    if (req.get("amount_gbp") or 0) > QUOTE_OVER_GBP and not req.get("quote_ref"):
        flags.append("quote_required")
    return sorted(set(flags))


def read_request(inp: Input, ctx) -> dict:
    text = inp.text or (read_text(ROOT / inp.file) if inp.file else None)
    if text:
        reply, _ = generate(ctx, SYSTEM_PROMPT, f"Request:\n{text}", Request)
        req = reply.model_dump()
    else:
        req = Request(**inp.model_dump(include=set(Request.model_fields))).model_dump()
    req["site"] = _site(req.get("site"))
    req["needed_by"] = _iso(req.get("needed_by"))
    return req


def run(inp: Input, ctx) -> Output:
    if not (inp.file or inp.text or inp.item):
        raise ValueError("Give a file, paste the request, or fill in the form")
    req = read_request(inp, ctx)
    flags = check(req)
    if flags:
        status, approver = "RETURNED", None
        answer = "Returned to the requester. To fix: " + ", ".join(f.replace("_", " ") for f in flags) + "."
    else:
        status, approver = "PENDING", approver_for(req["amount_gbp"])
        answer = f"Complete. Sent to the {approver} for approval (£{req['amount_gbp']:,.2f})."
    record = {**req, "status": status, "approver": approver}
    rid = ctx.store.add("requests", record)
    record["request_id"] = rid
    review_id = None
    if status == "PENDING":
        review_id = ctx.queue({"summary": f"{req['item']} for {req['site']}, £{req['amount_gbp']:,.2f}",
                               "request_id": rid, "fields": record}, reason=f"approval needed: {approver}")
    ctx.audit.append("ai", status.lower(), NAME, rid, {"flags": flags, "approver": approver})
    return Output(answer=answer, label=status, fields=record, flags=flags, review_id=review_id)


# ON DECISION: called by the server when a person approves or rejects this plugin's queue item
# SOURCE: NEW (kit)
def on_decision(row: dict, decision: str, ctx) -> None:
    rid = row.get("request_id")
    if rid:
        status = "APPROVED" if decision == "approve" else "REJECTED"
        ctx.store.update("requests", rid, status=status)
        ctx.audit.append(row.get("decided_by", "reviewer"), status.lower(), NAME, rid, {"queue_id": row.get("id")})


# MOCK MODEL: reads the three sample forms with regular expressions
# SOURCE: NEW (kit)
def _find(text, *patterns):
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            return m.group(1).strip(" .,:;")
    return None


def mock_reply(system: str, user: str) -> str:
    import json
    doc = user.split("Request:\n", 1)[-1]
    amount = _find(doc, r"(?:Amount|Cost):\s*£\s*([\d,]+\.?\d*)", r"£\s*([\d,]+\.?\d*)")
    low = doc.lower()
    category = ("ppe" if re.search(r"hi-vis|gloves|ppe|boots", low) else
                "parts" if re.search(r"part no|bearing|spare", low) else
                "equipment" if re.search(r"camera|laptop|tool", low) else None)
    return json.dumps({
        "requester": _find(doc, r"Requested by:\s*([^,\n]+)", r"thanks,\s*([A-Z][a-z]+)"),
        "site": _find(doc, r"Site:\s*([^\n]+)", r"\b(AV\d)\b"),
        "item": _find(doc, r"Item:\s*([^,\n]+)", r"Request:\s*([^\n]+)", r"get (\d+ new [^\n]+?) for"),
        "category": category,
        "amount_gbp": float(amount.replace(",", "")) if amount else None,
        "supplier": _find(doc, r"Supplier:\s*([^(\n]+)"),
        "quote_ref": _find(doc, r"quote\s+(Q-\d+)"),
        "needed_by": _find(doc, r"Needed by:\s*([^\n]+)"),
        "reason": _find(doc, r"Reason:\s*([^\n]+)", r"(the old ones [^.\n]+)"),
    })

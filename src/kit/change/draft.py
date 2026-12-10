#DRAFT.PY  (brief: "draft the impact assessment and risk record")
#Purpose: On submission, the model drafts the impact assessment and risk record for the owner to confirm.
#   Anchors: fixed headings, the risk categories and the low/medium/high scale from config/change.yaml (the schema
#   rejects anything outside them), and the request text itself. Every risk must quote the request; a quote that is
#   not word for word in the request is dropped (core grounding check), so the draft cannot invent grounds.
#Offline: mock_reply returns a fixed, scripted reply for the walk-through example (gatehouse visitor sign-in) and a
#   plain rule-based draft for anything else. With KIT_PROVIDER=azure (or anthropic, openai) the same code calls the model.
#Authorship: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit). Uses kit.core.structured.generate and kit.core.grounding.quote_score.

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

from kit.change.model import ChangeRequest, Reference, Risk, config
from kit.core.grounding import quote_score
from kit.core.structured import generate

NAME = "change_draft"
Level = Literal["low", "medium", "high"]


class DraftRisk(BaseModel):
    risk: str
    category: str
    likelihood: Level
    impact: Level
    mitigation: str
    quote: str = Field(description="Words from the request, copied exactly, that support this risk")


class Draft(BaseModel):
    who_is_affected: str
    what_changes: str
    dependencies: str
    quote: str = Field(description="Words from the request, copied exactly, that the assessment rests on")
    risks: list[DraftRisk] = Field(min_length=1, max_length=3)


def system_prompt() -> str:
    c = config()
    return ("You draft the impact assessment and risk record for one technology change request at an "
            "energy-from-waste company. Use only what the request says. Write short plain sentences. "
            f"Risk category must be one of {c['risk_categories']}. Likelihood and impact are low, medium or high. "
            "For the assessment and for each risk, copy the exact words from the request that support it into 'quote'. "
            "If the request does not support a risk, leave it out. Give one to three risks.")


def request_text(cr: ChangeRequest) -> str:
    return (f"Title: {cr.title}\nDescription: {cr.description}\nWork area: {cr.work_area}\nType: {cr.type}\n"
            f"Requester's impact: {cr.impact}; urgency: {cr.urgency}")


def draft(cr: ChangeRequest, ctx) -> list[str]:
    """Fill the AI-drafted fields on cr. Returns the quotes that failed the grounding check (dropped)."""
    reply, _ = generate(ctx, system_prompt(), request_text(cr), Draft)
    source = f"{cr.title}. {cr.description}"
    ok = lambda q: quote_score(q, source) >= 0.85                                   # noqa: E731
    cats = set(config()["risk_categories"])
    dropped = []
    risks, refs = [], []
    if ok(reply.quote):
        refs.append(Reference(field="impact_assessment", source=f"{cr.id} description", quote=reply.quote))
    else:
        dropped.append(reply.quote)
    for r in reply.risks:
        if r.category not in cats or not ok(r.quote):
            dropped.append(r.quote)
            continue
        risks.append(Risk(risk=r.risk, category=r.category, likelihood=r.likelihood, impact=r.impact,
                          mitigation=r.mitigation))
        refs.append(Reference(field="risks", source=f"{cr.id} description", quote=r.quote))
    cr.impact_assessment = (f"Who is affected: {reply.who_is_affected}\nWhat changes: {reply.what_changes}\n"
                            f"Dependencies: {reply.dependencies}")
    cr.risks, cr.references = risks, refs
    cr.ai_drafted, cr.confirmed_by = ["impact_assessment", "risks"], None
    return dropped


# MOCK MODEL: scripted reply for the walk-through; a plain draft otherwise
# SOURCE: NEW (kit)
SCRIPTED = {
    "who_is_affected": "Gatehouse staff, all visitors and contractors, and the site emergency response team.",
    "what_changes": "The paper visitor book is replaced by tablet sign-in linked to each visitor's induction record.",
    "dependencies": "Induction records must be available digitally; the gatehouse needs a reliable network connection.",
    "quote": "Visitors and contractors sign a paper book at the gatehouse",
    "risks": [
        {"risk": "Visitor personal data kept with no retention rule", "category": "data_security",
         "likelihood": "medium", "impact": "high",
         "mitigation": "Set a retention period with the data protection lead before go-live",
         "quote": "holds personal data with no retention rule"},
        {"risk": "No one knows who is on site during an evacuation if the tablet or network fails",
         "category": "operational", "likelihood": "low", "impact": "high",
         "mitigation": "Keep a printed visitor list as a fallback, refreshed every hour",
         "quote": "hard to search during an evacuation"},
    ],
}


def mock_reply(system: str, user: str) -> str:
    if "visitor" in user.lower() and "gatehouse" in user.lower():
        return json.dumps(SCRIPTED)
    desc = user.split("Description: ", 1)[-1].split("\n", 1)[0]
    first = desc.split(".")[0].strip()
    area = user.split("Work area: ", 1)[-1].split("\n", 1)[0]
    return json.dumps({
        "who_is_affected": f"Staff who use the current process in {area}.",
        "what_changes": first + ".", "dependencies": "To be confirmed by the owner.", "quote": first,
        "risks": [{"risk": "Staff keep using the old process", "category": "people", "likelihood": "medium",
                   "impact": "medium", "mitigation": "Retire the old process on go-live day", "quote": first}],
    })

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

from datetime import date, timedelta

from kit.change.model import ChangeRequest, Reference, Risk, Task, config, milestones_from_template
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


# MILESTONES: the AI tailors the template; it may not add or drop a slot, and it never sets dates
class PlannedTask(BaseModel):
    title: str
    work_area: Literal["IT", "HR", "Site", "PMO"]          # the area best placed to do it: cross-area work is a hand-off


class PlannedMilestone(BaseModel):
    slot: int
    name: str
    done_when: str
    tasks: list[PlannedTask] = Field(min_length=1, max_length=3)


class Plan(BaseModel):
    milestones: list[PlannedMilestone]


def propose_milestones(cr: ChangeRequest, ctx, start: date) -> bool:
    """Fill cr.milestones from the template, with AI-tailored names, goal posts and suggested tasks.
    Returns False (plain template kept) if the reply does not match the template's slots."""
    base = milestones_from_template(cr, start)
    slots = "\n".join(f"{i}. {m.name} (due {m.due})" for i, m in enumerate(base))
    system = ("You tailor a fixed milestone template to one technology change request. For every slot give: a specific "
              "milestone name (an outcome, not an activity), 'done_when' (one checkable sentence) and one to three tasks "
              "(activities that reach it), each with the work area best placed to do it (IT, HR, Site or PMO). "
              "Keep every slot, in order, and add none. Do not give dates.")
    user = f"{request_text(cr)}\nAssessment:\n{cr.impact_assessment or ''}\nTemplate slots:\n{slots}"
    cr.milestones = base
    try:
        plan, _ = generate(ctx, system, user, Plan)
    except ValueError:
        return False
    if sorted(p.slot for p in plan.milestones) != list(range(len(base))):
        return False
    for p in plan.milestones:
        m = base[p.slot]
        m.name, m.done_when, m.ai_drafted = p.name, p.done_when, True
        m.tasks = [Task(title=t.title, assignee=f"{t.work_area} team member", work_area=t.work_area,
                        due=m.due - timedelta(days=3), suggested=True) for t in p.tasks]
    return True


# CLOSEOUT: the AI drafts the review from facts taken from the record; it may only use those facts
class Closeout(BaseModel):
    outcome: str
    delivery: str
    lessons: str


def record_facts(cr: ChangeRequest) -> list[str]:
    facts = [f"Goal supported: {cr.linked_goal or 'not set'}"]
    for m in cr.milestones:
        late = (m.done_on - m.due).days if m.done_on else None
        when = "not recorded" if late is None else ("on time" if late <= 0 else f"{late} days late")
        facts.append(f"Milestone '{m.name}' due {m.due}, met {m.done_on or 'date not recorded'} ({when}); "
                     f"evidence: {'; '.join(m.readiness_evidence) or 'none'}")
    for r in cr.risks:
        facts.append(f"Risk logged: {r.risk} (likelihood {r.likelihood}, impact {r.impact}); mitigation: {r.mitigation}")
    facts.append(f"Board decisions: {len(cr.approvals)}")
    return facts


def draft_closeout(cr: ChangeRequest, ctx) -> str:
    system = ("Draft a short closeout review for a completed technology change. Use only the facts given. "
              "Three fields: outcome (what was delivered against the goal), delivery (timeliness, from the milestone "
              "dates), lessons (one or two, from late milestones or logged risks). Plain sentences.")
    reply, _ = generate(ctx, system, f"{request_text(cr)}\nFacts:\n" + "\n".join(f"- {f}" for f in record_facts(cr)), Closeout)
    return f"Outcome: {reply.outcome}\nDelivery: {reply.delivery}\nLessons: {reply.lessons}"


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


SCRIPTED_PLAN = [
    ("Sign-in fields and retention period agreed", "HSE and the data protection lead have signed off the fields and the retention period.",
     [("Agree sign-in fields with the HSE lead", "Site"), ("Agree the retention period with the data protection lead", "IT")]),
    ("Tablet sign-in built and linked to induction records", "A test visitor can sign in and their induction status shows.",
     [("Configure the sign-in app", "IT"), ("Connect it to the induction records", "HR")]),
    ("Evacuation list tested", "A drill produces a complete on-site list within two minutes.",
     [("Run an evacuation drill with the gatehouse team", "Site"), ("Print the fallback visitor list", "Site")]),
    ("Pilot live at one gatehouse", "Two weeks of sign-ins with no paper book in use.",
     [("Mount the tablet at the gatehouse", "Site"), ("Train each gatehouse shift", "Site")]),
    ("Live at all gatehouses", "Paper visitor books withdrawn at every site.", [("Roll out to remaining gatehouses", "IT")]),
    ("Closure review", "Closeout review written and lessons shared.", [("Collect feedback from gatehouse staff", "Site"), ("Record lessons in the register", "PMO")]),
]


def _mock_closeout(user: str) -> str:
    facts = [ln[2:] for ln in user.split("Facts:\n", 1)[1].splitlines() if ln.startswith("- ")]
    ms = [f for f in facts if f.startswith("Milestone")]
    late = [f.split("'")[1] for f in ms if "days late" in f]
    risks = [f.split(": ", 1)[1].split(" (")[0] for f in facts if f.startswith("Risk logged")]
    goal = facts[0].split(": ", 1)[1]
    return json.dumps({
        "outcome": f"All {len(ms)} milestones were met, supporting the goal: {goal}.",
        "delivery": (f"{len(late)} milestone(s) finished late: {', '.join(late)}." if late else "Every milestone was met on time."),
        "lessons": (f"Plan more time for '{late[0]}'. " if late else "Keep the same milestone plan for similar work. ")
                   + (f"Keep the mitigation for '{risks[0]}' in future plans." if risks else ""),
    })


def mock_reply(system: str, user: str) -> str:
    if "Facts:\n" in user:
        return _mock_closeout(user)
    walk = "visitor" in user.lower() and "gatehouse" in user.lower()
    if "Template slots:" in user:
        area = user.split("Work area: ", 1)[-1].split("\n", 1)[0]
        area = area if area in ("IT", "HR", "Site", "PMO") else "IT"
        slots = [ln.split(". ", 1)[1].rsplit(" (due", 1)[0] for ln in user.split("Template slots:\n", 1)[1].splitlines() if ". " in ln]
        if walk and len(slots) == len(SCRIPTED_PLAN):
            plan = [{"slot": i, "name": n, "done_when": d, "tasks": [{"title": a, "work_area": w} for a, w in t]}
                    for i, (n, d, t) in enumerate(SCRIPTED_PLAN)]
        else:
            plan = [{"slot": i, "name": n, "done_when": f"{n}: confirmed by the owner.", "tasks": [{"title": f"Plan the work for: {n}", "work_area": area}]}
                    for i, n in enumerate(slots)]
        return json.dumps({"milestones": plan})
    if walk:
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

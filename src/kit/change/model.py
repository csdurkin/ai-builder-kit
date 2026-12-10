#MODEL.PY  (brief: Change Management Tracking)
#Purpose: The change register's data model. One ChangeRequest holds its approvals, milestones and tasks, so a request
#   can be followed from idea to closure. Anchored fields (owner, priority, milestone dates) come from rules in
#   config/change.yaml, never from the model. AI-drafted fields carry references and stay drafts until confirmed.
#Primary Components:
#   ChangeRequest, Approval, Milestone, Task, Risk, Reference (Pydantic models)
#   default_owner, priority_for, risk_score, milestones_from_template (rules)
#   rag, overdue (derived on read, never stored)
#Authorship: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit)

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from kit.core.config import ROOT

CONFIG_PATH = ROOT / "config" / "change.yaml"


@lru_cache(maxsize=1)
def config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


WorkArea = Literal["IT", "PMO", "HR", "Site"]
ReqType = Literal["new_project", "change", "tech_debt", "technical_risk"]
Stage = Literal["idea_submitted", "decision_board", "project_board", "quarterly_tech_board",
                "change_management", "in_delivery", "closed"]
Status = Literal["active", "on_hold", "returned", "rejected"]
Level = Literal["low", "medium", "high"]
Progress = Literal["not_started", "in_progress", "done"]
Board = Literal["decision_board", "project_board", "quarterly_tech_board"]


# RECORDS
class Reference(BaseModel):
    """Where an AI-drafted field came from. The quote must appear word for word in the source."""
    field: str                                   # which field this supports, e.g. impact_assessment
    source: str                                  # e.g. "CR-004 description", "CR-002 closeout_review"
    quote: str


class Risk(BaseModel):
    risk: str
    category: str
    likelihood: Level
    impact: Level
    mitigation: str | None = None


class Approval(BaseModel):
    board: Board
    approver: str
    decision: Literal["approved", "rejected", "returned"]
    date: date
    notes: str | None = None


class Task(BaseModel):
    title: str
    assignee: str
    work_area: WorkArea                          # can differ from the request's area: that is a hand-off
    due: date
    status: Progress = "not_started"
    suggested: bool = False                      # proposed by the AI; the team keeps, edits or removes it


class Milestone(BaseModel):
    name: str
    owner: str
    due: date
    done_when: str | None = None                 # the goal post: how we know it is reached
    ai_drafted: bool = False                     # wording proposed by the AI, not yet edited by the team
    status: Progress = "not_started"
    done_on: date | None = None
    readiness_evidence: list[str] = []
    stakeholders_notified: bool = False
    tasks: list[Task] = []


class ChangeRequest(BaseModel):
    # Step 1: intake form (all required; checked in the browser and again here)
    id: str
    title: str = Field(min_length=5)
    description: str = Field(min_length=20)
    requester: str
    work_area: WorkArea
    type: ReqType
    impact: Level                                # form dropdown; feeds priority
    urgency: Level                               # form dropdown; feeds priority
    # Step 2: intake and assessment
    owner: str | None = None                     # rule: default_owner(); editable
    priority: Level | None = None                # rule: priority_for(impact, urgency)
    linked_goal: str | None = None               # dropdown from config goals; AI may suggest
    impact_assessment: str | None = None         # AI draft, anchored
    risks: list[Risk] = []                       # AI draft, anchored
    related_items: list[str] = []                # open tech debt or technical risk items shown to the boards
    references: list[Reference] = []             # sources for every AI-drafted field
    ai_drafted: list[str] = []                   # fields still awaiting the owner's confirmation
    confirmed_by: str | None = None
    # Steps 3 to 5: boards
    approvals: list[Approval] = []
    # Steps 6 to 9: change management and delivery
    milestones: list[Milestone] = []
    # Lifecycle
    stage: Stage = "idea_submitted"
    status: Status = "active"
    created_at: date
    updated_at: date | None = None
    closed_at: date | None = None
    closeout_review: str | None = None


# RULES (anchors: config, not the model)
def default_owner(work_area: str) -> str:
    return config()["default_owners"][work_area]


def priority_for(impact: str, urgency: str) -> str:
    return config()["priority_matrix"][impact][urgency]


def risk_score(r: Risk) -> int:
    scale = config()["risk_scale"]
    return scale[r.likelihood] * scale[r.impact]


def escalate_to_quarterly_board(cr: ChangeRequest) -> bool:
    """A technical risk scoring at or above the threshold goes straight to the Quarterly Tech Board."""
    limit = config()["risk_escalation_score"]
    return cr.type == "technical_risk" and any(risk_score(r) >= limit for r in cr.risks)


def first_stage(cr: ChangeRequest) -> str:
    """Where a request goes after intake. New projects and changes pass the boards; backlog items do not, unless escalated."""
    if cr.type in ("new_project", "change"):
        return "decision_board"
    return "quarterly_tech_board" if escalate_to_quarterly_board(cr) else "change_management"


def milestones_from_template(cr: ChangeRequest, start: date) -> list[Milestone]:
    """Template names and rule-based dates. The model may later tailor names; it never sets dates."""
    owner = cr.owner or default_owner(cr.work_area)
    return [Milestone(name=m["name"], owner=owner, due=start + timedelta(days=m["offset_days"]))
            for m in config()["milestone_templates"][cr.type]]


def apply_intake_rules(cr: ChangeRequest) -> ChangeRequest:
    """Step 2, rule part: owner, priority and next stage. Leaves AI-drafted fields alone."""
    cr.owner = cr.owner or default_owner(cr.work_area)
    cr.priority = cr.priority or priority_for(cr.impact, cr.urgency)
    if cr.stage == "idea_submitted" and cr.status == "active":
        cr.stage = first_stage(cr)
    return cr


# DERIVED ON READ (never stored, so never stale)
def overdue(cr: ChangeRequest, today: date) -> list[dict]:
    if cr.stage == "closed" or cr.status == "rejected":
        return []
    items = []
    for m in cr.milestones:
        if m.status != "done" and m.due < today:
            items.append({"kind": "milestone", "name": m.name, "owner": m.owner, "due": m.due,
                          "days_late": (today - m.due).days})
        for t in m.tasks:
            if t.status != "done" and t.due < today:
                items.append({"kind": "task", "name": t.title, "owner": t.assignee, "due": t.due,
                              "days_late": (today - t.due).days})
    return items


def rag(cr: ChangeRequest, today: date) -> str | None:
    """None for closed, rejected or pre-delivery requests with no milestones."""
    if cr.stage == "closed" or cr.status == "rejected" or not cr.milestones:
        return None
    if overdue(cr, today):
        return "red"
    window = today + timedelta(days=config()["amber_window_days"])
    if any(m.status == "not_started" and m.due <= window for m in cr.milestones):
        return "amber"
    return "green"

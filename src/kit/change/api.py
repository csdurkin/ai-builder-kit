#API.PY
#Purpose: The change register's routes, as a Flask blueprint the core server registers. Every action checks the
#   caller's role first. Roles are Entra-style group names from config/change.yaml; locally the page sends the chosen
#   persona in the X-User header, and current_user() maps it to a group. In production only current_user() changes:
#   it would read the user and groups from the Entra ID token.
#Routes:
#   GET  /change                              the page (static/change.html)
#   GET  /api/cm/config                       personas, groups, lists for dropdowns
#   GET  /api/cm/changes                      all requests, with RAG, overdue and risk scores worked out
#   POST /api/cm/changes                      requester submits the intake form
#   POST /api/cm/changes/<id>/assess          owner writes or edits the assessment and risks
#   POST /api/cm/changes/<id>/confirm         owner confirms AI-drafted fields
#   POST /api/cm/changes/<id>/decision        board approves, returns or rejects
#   POST /api/cm/changes/<id>/milestones      owner asks the AI to propose milestones and tasks from the template
#   POST /api/cm/changes/<id>/milestones/add  team or owner adds a milestone
#   PATCH /api/cm/changes/<id>/milestones/<n> team or owner renames or removes a milestone
#   POST /api/cm/changes/<id>/milestones/<n>/done   owner marks a milestone done; returns the stakeholder notice
#   POST /api/cm/changes/<id>/tasks           team adds a task to a milestone
#   PATCH /api/cm/changes/<id>/tasks          team moves or reassigns a task (reassigning is the hand-off)
#   POST /api/cm/changes/<id>/close           owner closes with a closeout review
#   POST /api/cm/reset                        reload the seed data (demo only)
#Authorship: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit)

from __future__ import annotations

from datetime import date
from pathlib import Path

from flask import Blueprint, jsonify, request, send_from_directory
from pydantic import ValidationError

from kit.change.model import (Approval, ChangeRequest, Risk, Task, apply_intake_rules, config,
                              milestones_from_template, overdue, rag, risk_score)
from kit.change.seed import KIND

STATIC = Path(__file__).resolve().parents[1] / "core" / "static"
NEXT_STAGE = {"decision_board": "project_board", "project_board": "quarterly_tech_board",
              "quarterly_tech_board": "change_management"}


class Denied(Exception):
    pass


def current_user() -> dict:
    """Who is calling, and their group. Local: X-User header from the page's switcher.
    Production: replace with the signed-in user and groups from the Entra ID token. Nothing else changes."""
    name = request.headers.get("X-User", "")
    persona = next((p for p in config()["personas"] if p["name"] == name), None)
    if not persona:
        raise Denied("Unknown user. Pick who you are viewing as.")
    return {"name": name, "group": persona["group"], **config()["groups"][persona["group"]]}


def require(view: str, **match) -> dict:
    user = current_user()
    if user["view"] != view or any(user.get(k) != v for k, v in match.items()):
        raise Denied(f"{user['name']} ({user['group']}) may not do this.")
    return user


def persona_for(group: str) -> str:
    return next(p["name"] for p in config()["personas"] if p["group"] == group)


def next_step(cr: ChangeRequest, ready: bool) -> dict | None:
    """Who acts next, and what they do. Drives the page's "Next step" banner."""
    if cr.status == "rejected" or cr.stage == "closed":
        return None
    if cr.stage in ("idea_submitted", *NEXT_STAGE) and (not ready or cr.status == "returned"):
        what = "Add the missing information and confirm" if cr.status == "returned" else "Write and confirm the assessment"
        return {"who": cr.owner, "action": what}
    if cr.stage in NEXT_STAGE:
        board = {"decision_board": "DecisionBoard", "project_board": "ProjectBoard",
                 "quarterly_tech_board": "QuarterlyTechBoard"}[cr.stage]
        return {"who": persona_for(f"CM-Approvers-{board}"), "action": "Approve, return or reject"}
    if not cr.milestones:
        return {"who": cr.owner, "action": "Create milestones from the template"}
    m = next((m for m in cr.milestones if m.status != "done"), None)
    if m is None:
        return {"who": cr.owner, "action": "Write the closeout review and close"}
    if not m.tasks:
        return {"who": persona_for(f"CM-Team-{cr.work_area}"), "action": f'Break "{m.name}" into tasks'}
    t = next((t for t in m.tasks if t.status != "done"), None)
    if t:
        return {"who": persona_for(f"CM-Team-{t.work_area}"), "action": f'Complete task "{t.title}"'}
    return {"who": cr.owner, "action": f'Mark "{m.name}" done with evidence'}


def make_blueprint(get_store, get_audit, get_ctx=None) -> Blueprint:
    bp = Blueprint("change", __name__)

    def load(cid: str) -> ChangeRequest:
        rec = get_store().get(KIND, cid)
        if not rec:
            raise KeyError(f"No change request {cid}")
        return ChangeRequest(**rec)

    def save(cr: ChangeRequest, actor: str, action: str, detail: dict | None = None):
        cr.updated_at = date.today()
        data = cr.model_dump(mode="json")
        store = get_store()
        records = store._read(KIND)
        records[cr.id] = {**records.get(cr.id, {}), **data}
        store._write(KIND, records)
        get_audit().append(actor, action, "change", cr.id, detail or {})
        return view_of(cr)

    def view_of(cr: ChangeRequest) -> dict:
        today = date.today()
        out = cr.model_dump(mode="json")
        out["rag"] = rag(cr, today)
        out["overdue"] = [{**o, "due": o["due"].isoformat()} for o in overdue(cr, today)]
        out["risk_scores"] = [risk_score(r) for r in cr.risks]
        out["ready_for_board"] = ready = bool(cr.impact_assessment) and not cr.ai_drafted and bool(cr.confirmed_by)
        out["next"] = next_step(cr, ready)
        return out

    @bp.errorhandler(Denied)
    def denied(e):
        return jsonify({"err": str(e)}), 403

    @bp.errorhandler(KeyError)
    def missing(e):
        return jsonify({"err": str(e.args[0])}), 404

    @bp.errorhandler(ValidationError)
    def invalid(e):
        return jsonify({"err": "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())}), 400

    @bp.errorhandler(ValueError)
    def bad(e):
        return jsonify({"err": str(e)}), 400

    @bp.get("/change")
    def page():
        return send_from_directory(STATIC, "change.html")

    @bp.get("/api/cm/config")
    def cfg():
        c = config()
        keys = ("work_areas", "types", "stages", "boards", "goals", "groups", "personas", "risk_categories")
        return jsonify({k: c[k] for k in keys})

    @bp.post("/api/cm/reset")
    def reset():
        from kit.change.seed import seed
        ids = seed(get_store())
        get_audit().append(request.headers.get("X-User", "demo"), "demo_reset", "change", None, {"count": len(ids)})
        return jsonify({"count": len(ids)})

    @bp.get("/api/cm/changes")
    def list_changes():
        rows = [view_of(ChangeRequest(**r)) for r in get_store().list(KIND)]
        return jsonify(sorted(rows, key=lambda r: r["id"]))

    @bp.post("/api/cm/changes")
    def submit():
        user = require("requester")
        body = request.get_json(silent=True) or {}
        n = max([int(r["id"].split("-")[1]) for r in get_store().list(KIND)] + [0]) + 1
        fields = {k: body.get(k) for k in ("title", "description", "work_area", "type", "impact", "urgency",
                                           "linked_goal")}
        if fields["linked_goal"] and fields["linked_goal"] not in config()["goals"]:
            raise ValueError("linked_goal must come from the goals list")
        cr = ChangeRequest(id=f"CR-{n:03d}", requester=user["name"], created_at=date.today(), **fields)
        apply_intake_rules(cr)
        save(cr, user["name"], "submitted", {"stage": cr.stage, "owner": cr.owner, "priority": cr.priority})
        if get_ctx:                                             # the model drafts the assessment and risks at once
            from kit.change import draft as drafter
            dropped = drafter.draft(cr, get_ctx(drafter))
            save(cr, "ai", "drafted_assessment", {"risks": len(cr.risks), "dropped_ungrounded": dropped})
        return jsonify(view_of(cr)), 201

    @bp.post("/api/cm/changes/<cid>/assess")
    def assess(cid):
        user = require("owner")
        cr = load(cid)
        body = request.get_json(silent=True) or {}
        if body.get("impact_assessment"):
            cr.impact_assessment = body["impact_assessment"]
        if body.get("risks") is not None:
            cr.risks = [Risk(**r) for r in body["risks"]]
        cr.ai_drafted = [f for f in cr.ai_drafted if f not in ("impact_assessment", "risks")] \
            if not body.get("ai") else sorted(set(cr.ai_drafted) | {"impact_assessment", "risks"})
        cr.confirmed_by = None if cr.ai_drafted else user["name"]
        return jsonify(save(cr, "ai" if body.get("ai") else user["name"], "assessed"))

    @bp.post("/api/cm/changes/<cid>/confirm")
    def confirm(cid):
        user = require("owner")
        cr = load(cid)
        if not cr.impact_assessment:
            raise ValueError("Write the impact assessment first")
        confirmed, cr.ai_drafted, cr.confirmed_by = cr.ai_drafted, [], user["name"]
        if cr.status == "returned":
            cr.status = "active"                                # resubmitted to the same board
        return jsonify(save(cr, user["name"], "confirmed_drafts", {"fields": confirmed}))

    @bp.post("/api/cm/changes/<cid>/decision")
    def decide(cid):
        cr = load(cid)
        user = require("approver", board=cr.stage)
        body = request.get_json(silent=True) or {}
        decision = body.get("decision")
        if decision not in ("approved", "returned", "rejected"):
            raise ValueError("decision must be approved, returned or rejected")
        if decision != "approved" and not body.get("notes"):
            raise ValueError("Give a reason when returning or rejecting")
        if decision == "approved" and not view_of(cr)["ready_for_board"]:
            raise ValueError("The owner has not confirmed the assessment yet")
        cr.approvals.append(Approval(board=cr.stage, approver=user["name"], decision=decision, date=date.today(),
                                     notes=body.get("notes")))
        if decision == "approved":
            cr.stage, cr.status = NEXT_STAGE[cr.stage], "active"
        else:
            cr.status = decision
        return jsonify(save(cr, user["name"], f"board_{decision}", {"board": cr.approvals[-1].board}))

    @bp.post("/api/cm/changes/<cid>/milestones")
    def make_milestones(cid):
        user = require("owner")
        cr = load(cid)
        if cr.stage != "change_management":
            raise ValueError("Milestones are set once the request reaches change management")
        tailored = False
        if get_ctx:
            from kit.change import draft as drafter
            tailored = drafter.propose_milestones(cr, get_ctx(drafter), date.today())
        else:
            cr.milestones = milestones_from_template(cr, start=date.today())
        cr.stage = "in_delivery"
        return jsonify(save(cr, "ai" if tailored else user["name"], "milestones_proposed",
                            {"count": len(cr.milestones), "ai_tailored": tailored}))

    def require_team_or_owner(cr: ChangeRequest) -> dict:
        user = current_user()
        if user["view"] == "owner" and user["name"] == cr.owner:
            return user
        if user["view"] == "team" and user.get("work_area") in (cr.work_area, "IT" if cr.work_area == "PMO" else None):
            return user
        raise Denied(f"{user['name']} may not change this plan.")

    @bp.post("/api/cm/changes/<cid>/milestones/add")
    def add_milestone(cid):
        cr = load(cid)
        user = require_team_or_owner(cr)
        body = request.get_json(silent=True) or {}
        from kit.change.model import Milestone
        m = Milestone(name=body.get("name") or "", owner=cr.owner, due=body.get("due"), done_when=body.get("done_when"))
        if not m.name.strip():
            raise ValueError("Give the milestone a name")
        cr.milestones.append(m)
        cr.milestones.sort(key=lambda x: x.due)
        return jsonify(save(cr, user["name"], "milestone_added", {"milestone": m.name}))

    @bp.patch("/api/cm/changes/<cid>/milestones/<int:n>")
    def edit_milestone(cid, n):
        cr = load(cid)
        user = require_team_or_owner(cr)
        body = request.get_json(silent=True) or {}
        m = cr.milestones[n]
        if body.get("remove"):
            if m.status == "done":
                raise ValueError("A completed milestone cannot be removed")
            cr.milestones.pop(n)
            return jsonify(save(cr, user["name"], "milestone_removed", {"milestone": m.name}))
        for k in ("name", "done_when"):
            if body.get(k):
                setattr(m, k, body[k])
        m.ai_drafted = False
        return jsonify(save(cr, user["name"], "milestone_edited", {"milestone": m.name}))

    @bp.post("/api/cm/changes/<cid>/milestones/<int:n>/done")
    def milestone_done(cid, n):
        user = require("owner")
        cr = load(cid)
        body = request.get_json(silent=True) or {}
        if not body.get("evidence"):
            raise ValueError("Readiness evidence is required")
        m = cr.milestones[n]
        m.status, m.stakeholders_notified, m.done_on = "done", True, date.today()
        m.readiness_evidence.append(body["evidence"])
        nxt = next((x for x in cr.milestones if x.status != "done"), None)
        notice = config()["milestone_notice"].format(
            id=cr.id, title=cr.title, milestone=m.name, date=date.today().isoformat(), owner=user["name"],
            evidence=body["evidence"], next=f"{nxt.name} (due {nxt.due})" if nxt else "none, ready to close",
            goal=cr.linked_goal or "not set")
        out = save(cr, user["name"], "milestone_done", {"milestone": m.name, "notice": notice})
        return jsonify({**out, "notice": notice})

    @bp.post("/api/cm/changes/<cid>/tasks")
    def add_task(cid):
        user = require("team")
        cr = load(cid)
        body = request.get_json(silent=True) or {}
        task = Task(title=body.get("title"), assignee=body.get("assignee") or user["name"],
                    work_area=body.get("work_area") or user["work_area"], due=body.get("due"))
        cr.milestones[int(body.get("milestone", 0))].tasks.append(task)
        return jsonify(save(cr, user["name"], "task_added", {"task": task.title}))

    @bp.patch("/api/cm/changes/<cid>/tasks")
    def update_task(cid):
        user = require("team")
        cr = load(cid)
        body = request.get_json(silent=True) or {}
        tasks = cr.milestones[int(body["milestone"])].tasks
        t = tasks[int(body["task"])]
        if t.work_area != user["work_area"]:
            raise Denied(f"This task belongs to {t.work_area}")
        detail = {"task": t.title}
        if body.get("remove"):
            tasks.remove(t)
            return jsonify(save(cr, user["name"], "task_removed", detail))
        t.suggested = False
        if body.get("status"):
            t.status = body["status"]
            detail["status"] = t.status
        if body.get("work_area") and body["work_area"] != t.work_area:
            detail["handed_from"], t.work_area = t.work_area, body["work_area"]
            t.assignee = body.get("assignee") or f"{t.work_area} team member"
            detail["handed_to"] = t.work_area
        Task.model_validate(t.model_dump())
        return jsonify(save(cr, user["name"], "task_updated", detail))

    @bp.post("/api/cm/changes/<cid>/closeout/draft")
    def closeout_draft(cid):
        user = require("owner")
        cr = load(cid)
        if any(m.status != "done" for m in cr.milestones) or not cr.milestones:
            raise ValueError("Every milestone must be done before the closeout review")
        from kit.change import draft as drafter
        cr.closeout_review = drafter.draft_closeout(cr, get_ctx(drafter))
        cr.ai_drafted = sorted(set(cr.ai_drafted) | {"closeout_review"})
        return jsonify(save(cr, "ai", "closeout_drafted", {"requested_by": user["name"]}))

    @bp.post("/api/cm/changes/<cid>/close")
    def close(cid):
        user = require("owner")
        cr = load(cid)
        body = request.get_json(silent=True) or {}
        if any(m.status != "done" for m in cr.milestones):
            raise ValueError("Every milestone must be done before closing")
        if not body.get("closeout_review"):
            raise ValueError("Write the closeout review")
        cr.closeout_review, cr.stage, cr.closed_at = body["closeout_review"], "closed", date.today()
        cr.ai_drafted = [f for f in cr.ai_drafted if f != "closeout_review"]       # the owner has confirmed it
        return jsonify(save(cr, user["name"], "closed"))

    return bp

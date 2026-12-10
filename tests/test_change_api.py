# Change register API: the full demo path, and role checks. Offline.
# AUTHORSHIP: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit)
import pytest


@pytest.fixture
def client(settings):
    from kit.change.seed import seed
    from kit.core.server import create_app
    from kit.core.storage import Store
    seed(Store(settings.state_dir / "store"))
    return create_app(settings).test_client()


def call(client, method, url, user, body=None):
    r = client.open(url, method=method, json=body or {}, headers={"X-User": user})
    return r.status_code, r.get_json()


def test_demo_path(client):
    s, cr = call(client, "POST", "/api/cm/changes", "Requester", {
        "title": "Room booking screens", "description": "Meeting rooms are double booked because nobody can see who has them.",
        "work_area": "IT", "type": "new_project", "impact": "medium", "urgency": "high", "linked_goal": None})
    assert s == 201 and cr["owner"] == "IT owner" and cr["priority"] == "high" and cr["stage"] == "decision_board"
    cid = cr["id"]
    s, out = call(client, "POST", f"/api/cm/changes/{cid}/decision", "Decision Board approver", {"decision": "approved"})
    assert s == 400                                                   # not assessed yet
    assert call(client, "POST", f"/api/cm/changes/{cid}/assess", "IT owner", {
        "impact_assessment": "All office staff.", "risks": [{"risk": "Low uptake", "category": "people",
                                                             "likelihood": "low", "impact": "medium"}]})[0] == 200
    assert call(client, "POST", f"/api/cm/changes/{cid}/confirm", "IT owner")[0] == 200
    for who in ("Decision Board approver", "Project Board approver", "Quarterly Tech Board approver"):
        s, out = call(client, "POST", f"/api/cm/changes/{cid}/decision", who, {"decision": "approved"})
        assert s == 200
    assert out["stage"] == "change_management"
    s, out = call(client, "POST", f"/api/cm/changes/{cid}/milestones", "IT owner")
    assert out["stage"] == "in_delivery" and len(out["milestones"]) == 6
    assert call(client, "POST", f"/api/cm/changes/{cid}/tasks", "IT team member",
                {"milestone": 0, "title": "Pick screen model", "due": "2027-01-05"})[0] == 200
    s, out = call(client, "PATCH", f"/api/cm/changes/{cid}/tasks", "IT team member", {"milestone": 0, "task": 0, "work_area": "Site"})
    assert out["milestones"][0]["tasks"][0]["work_area"] == "Site"
    s, out = call(client, "POST", f"/api/cm/changes/{cid}/milestones/0/done", "IT owner", {"evidence": "Design signed off"})
    assert s == 200 and "Design agreed" in out["notice"] and out["milestones"][0]["stakeholders_notified"]


def test_roles_enforced(client):
    assert call(client, "POST", "/api/cm/changes/CR-003/decision", "Decision Board approver", {"decision": "approved"})[0] == 403  # wrong board
    assert call(client, "POST", "/api/cm/changes/CR-003/decision", "Project Board approver", {"decision": "approved"})[0] == 200
    assert call(client, "POST", "/api/cm/changes", "IT owner", {})[0] == 403                                    # owners don't submit
    assert call(client, "POST", "/api/cm/changes", "Nobody", {})[0] == 403


def test_return_needs_reason(client):
    assert call(client, "POST", "/api/cm/changes/CR-003/decision", "Project Board approver", {"decision": "returned"})[0] == 400


def test_next_step_guides_the_demo(client):
    s, cr = call(client, "POST", "/api/cm/changes", "Requester", {
        "title": "Room booking screens", "description": "Meeting rooms are double booked because nobody can see who has them.",
        "work_area": "IT", "type": "new_project", "impact": "low", "urgency": "low"})
    assert cr["next"] == {"who": "IT owner", "action": "Write and confirm the assessment"}
    call(client, "POST", f"/api/cm/changes/{cr['id']}/assess", "IT owner", {"impact_assessment": "Office staff."})
    s, cr = call(client, "POST", f"/api/cm/changes/{cr['id']}/confirm", "IT owner")
    assert cr["next"]["who"] == "Decision Board approver"
    s, rows = call(client, "GET", "/api/cm/changes", "Requester")
    nxt = {r["id"]: r["next"] for r in rows}
    assert nxt["CR-004"]["who"] == "Site team member" and nxt["CR-011"] is None


def test_returned_request_can_be_resubmitted(client):
    s, cr = call(client, "POST", "/api/cm/changes/CR-007/assess", "IT owner", {"impact_assessment": "Used by 12 analysts."})
    s, cr = call(client, "POST", "/api/cm/changes/CR-007/confirm", "IT owner")
    assert cr["status"] == "active" and cr["next"]["who"] == "Decision Board approver"


def test_reset_reloads_seed(client):
    call(client, "POST", "/api/cm/changes/CR-003/decision", "Project Board approver", {"decision": "approved"})
    assert call(client, "POST", "/api/cm/reset", "Requester")[1]["count"] == 13


DEMO = {"title": "Digital visitor sign-in for the site gatehouse",
        "description": "Visitors and contractors sign a paper book at the gatehouse. The book is hard to search during an "
                       "evacuation and holds personal data with no retention rule. Replace it with tablet sign-in "
                       "linked to each visitor's induction record.",
        "work_area": "IT", "type": "new_project", "impact": "high", "urgency": "medium",
        "linked_goal": "Company: safe, reliable operations at every site"}


def test_submit_drafts_grounded_assessment(client):
    s, cr = call(client, "POST", "/api/cm/changes", "Requester", DEMO)
    assert s == 201 and cr["ai_drafted"] == ["impact_assessment", "risks"] and len(cr["risks"]) == 2
    assert cr["impact_assessment"].startswith("Who is affected:") and len(cr["references"]) == 3
    assert cr["next"]["who"] == "IT owner" and not cr["ready_for_board"]


def test_ungrounded_quote_is_dropped(client, monkeypatch):
    from kit.change import draft
    bad = dict(draft.SCRIPTED, risks=[dict(draft.SCRIPTED["risks"][0], quote="the tablets are made of cheese")])
    monkeypatch.setattr(draft, "SCRIPTED", bad)
    s, cr = call(client, "POST", "/api/cm/changes", "Requester", DEMO)
    assert cr["risks"] == []


def test_ai_proposes_milestones_with_tasks_and_team_edits(client):
    s, cr = call(client, "POST", "/api/cm/changes", "Requester", DEMO)
    i = cr["id"]
    call(client, "POST", f"/api/cm/changes/{i}/confirm", "IT owner")
    for who in ("Decision Board approver", "Project Board approver", "Quarterly Tech Board approver"):
        call(client, "POST", f"/api/cm/changes/{i}/decision", who, {"decision": "approved"})
    s, cr = call(client, "POST", f"/api/cm/changes/{i}/milestones", "IT owner")
    ms = cr["milestones"]
    assert len(ms) == 6 and ms[2]["name"] == "Evacuation list tested" and ms[2]["ai_drafted"]
    assert all(m["tasks"] and m["done_when"] for m in ms)
    assert cr["next"] == {"who": "Site team member", "action": 'Complete task "Agree sign-in fields with the HSE lead"'}
    assert {t["work_area"] for m in ms for t in m["tasks"]} == {"IT", "HR", "Site"}           # work spread across areas
    s, cr = call(client, "PATCH", f"/api/cm/changes/{i}/milestones/4", "IT team member", {"name": "Live at both gatehouses"})
    assert cr["milestones"][4]["name"] == "Live at both gatehouses" and not cr["milestones"][4]["ai_drafted"]
    s, cr = call(client, "POST", f"/api/cm/changes/{i}/milestones/add", "IT team member",
                 {"name": "Data protection impact assessment signed", "due": "2026-12-30"})
    assert len(cr["milestones"]) == 7
    assert call(client, "PATCH", f"/api/cm/changes/{i}/milestones/0", "HR team member", {"name": "x"})[0] == 403


def test_ai_drafts_closeout_then_owner_closes(client):
    s, cr = call(client, "POST", "/api/cm/changes/CR-013/closeout/draft", "IT owner")
    assert s == 200 and "1 milestone(s) finished late: Change implemented" in cr["closeout_review"]
    assert "closeout_review" in cr["ai_drafted"]
    s, cr = call(client, "POST", "/api/cm/changes/CR-013/close", "IT owner", {"closeout_review": cr["closeout_review"]})
    assert cr["stage"] == "closed" and "closeout_review" not in cr["ai_drafted"]

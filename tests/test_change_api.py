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

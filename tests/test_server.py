# The Flask server: every plugin gets a route, samples run, queue decisions are logged, OpenAPI is generated.
# AUTHORSHIP: drafted by Claude; reviewed by Connor.
import io

import pytest

from kit.core.server import create_app


@pytest.fixture
def client(settings):
    return create_app(settings).test_client()


def test_health_and_manifest(client):
    assert client.get("/api/health").json["provider"] == "mock"
    names = {p["name"] for p in client.get("/api/plugins").json}
    assert {"ask_docs", "extract", "table_qa", "workflow", "portfolio", "triage", "themes"} <= names


def test_every_sample_runs(client):
    for p in client.get("/api/plugins").json:
        for sample in p["samples"]:
            r = client.post(f"/api/{p['name']}", json=sample)
            assert r.status_code == 200, (p["name"], r.json)
            assert "output" in r.json and r.json["meta"]["usage"]["calls"] >= 1


def test_bad_input_is_400_and_unknown_plugin_404(client):
    assert client.post("/api/ask_docs", json={"nope": 1}).status_code == 400
    assert client.post("/api/nothing", json={}).status_code == 404


def test_queue_decision_is_audited(client):
    r = client.post("/api/extract", json={"file": "data/extract/inv_002.txt", "schema": "invoice"})
    rid = r.json["output"]["review_id"]
    assert rid and any(q["id"] == rid for q in client.get("/api/queue?status=pending").json)
    assert client.post(f"/api/queue/{rid}", json={"decision": "approve", "note": "checked with supplier"}).json["status"] == "approved"
    assert any(e["action"] == "approve" and e["subject_id"] == rid for e in client.get("/api/audit").json)


def test_upload_makes_document_searchable(client):
    data = {"file": (io.BytesIO(b"# Car park\n\nVisitors park in bay 7 beside the gatehouse."), "car_park.md")}
    assert client.post("/api/upload", data=data, content_type="multipart/form-data").status_code == 200
    r = client.post("/api/ask_docs", json={"question": "Where do visitors park beside the gatehouse?"})
    assert "car_park.md" in r.json["output"]["citations"]
    from kit.core.config import ROOT
    from kit.core.plugin import reload_corpus
    (ROOT / "data" / "uploads" / "car_park.md").unlink()
    reload_corpus()


def test_openapi_lists_every_plugin(client):
    spec = client.get("/openapi.json").json
    assert {"/api/ask_docs", "/api/extract", "/api/table_qa"} <= set(spec["paths"])
    assert "extract_Input" in spec["components"]["schemas"]


def test_eval_route_writes_results(client):
    r = client.post("/api/table_qa/eval", json={})
    assert r.status_code == 200 and r.json["summary"]["n"] == 9
    assert "table_qa" in client.get("/api/results").json


def test_workflow_approval_updates_the_request(client, settings):
    from kit.core.storage import Store
    out = client.post("/api/workflow", json={"file": "data/workflow/form_001.txt"}).json["output"]
    assert out["label"] == "PENDING" and out["fields"]["approver"] == "Site manager"
    client.post(f"/api/queue/{out['review_id']}", json={"decision": "approve", "actor": "site.manager"})
    request = Store(settings.state_dir / "store").get("requests", out["fields"]["request_id"])
    assert request["status"] == "APPROVED"
    assert any(e["action"] == "approved" and e["subject_id"] == request["id"] for e in client.get("/api/audit").json)

# The Flask server: every plugin gets a route, samples run, runs are audited, OpenAPI is generated.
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
            assert "output" in r.json                   # a filled-in form may need no model call


def test_bad_input_is_400_and_unknown_plugin_404(client):
    assert client.post("/api/ask_docs", json={"nope": 1}).status_code == 400
    assert client.post("/api/nothing", json={}).status_code == 404


def test_runs_are_audited(client):
    client.post("/api/extract", json={"file": "data/extract/inv_002.txt", "schema": "invoice"})
    assert any(e["action"] == "extracted" for e in client.get("/api/audit").json)
    assert client.get("/api/queue").status_code >= 400          # the review queue was removed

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


def test_workflow_routes_and_stores_the_request(client, settings):
    from kit.core.storage import Store
    out = client.post("/api/workflow", json={"file": "data/workflow/form_001.txt"}).json["output"]
    assert out["label"] == "PENDING" and out["fields"]["approver"] == "Site manager"
    request = Store(settings.state_dir / "store").get("requests", out["fields"]["request_id"])
    assert request["status"] == "PENDING"

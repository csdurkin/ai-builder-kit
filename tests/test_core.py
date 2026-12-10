# Unit tests for the shared core: offline, no model calls except the mock.
# AUTHORSHIP: drafted by Claude; reviewed by Connor.
import json

import pytest

from kit.core.cache import Cache, CachedClient
from kit.core.grounding import is_grounded, quote_score
from kit.core.loaders import Chunk, load_dir, load_table
from kit.core.providers import LLMResult, MockClient
from kit.core.retrieval import cite, retrieve
from kit.core.storage import AuditLog, Store
from kit.core.structured import flag_fields, parse_json
from kit.core.config import ROOT


def test_parse_json_tolerates_fences_prose_and_python_literals():
    assert parse_json('Sure:\n```json\n{"a": 1, "b": [1, 2,],}\n```') == {"a": 1, "b": [1, 2]}
    assert parse_json("{'x': True}".replace("'", '"')) == {"x": True}
    assert parse_json('{"x": None, "y": False}') == {"x": None, "y": False}
    with pytest.raises(ValueError):
        parse_json("no json here")


def test_flag_fields_below_threshold():
    assert flag_fields({"a": 0.9, "b": 0.5, "c": None}, 0.7) == ["b", "c"]


def test_grounding_allows_small_differences():
    src = "A fire watch stays in place during the work and continues for 60 minutes after hot work ends."
    assert quote_score("continues for 60 minutes after hot work ends", src) == 1.0
    assert quote_score("Continues for sixty minutes after hot work ends", src) > 0.7
    assert quote_score("Permits last a week", src) < 0.6
    ok, chunk = is_grounded("continues for 60 minutes", [Chunk("a.md", "unrelated"), Chunk("b.md", src)])
    assert ok and chunk.source == "b.md"


def test_loaders_read_every_sample_format_with_pages():
    chunks = load_dir(ROOT / "data" / "docs")
    sources = {c.source for c in chunks}
    assert {"hse_permit_to_work.md", "ops_planned_outage_procedure.pdf", "waste_acceptance_procedure.docx"} <= sources
    pdf_pages = {c.page for c in chunks if c.source.endswith(".pdf")}
    assert pdf_pages == {1, 2, 3}
    df = load_table(ROOT / "data" / "ops" / "site_daily.xlsx")
    assert len(df) == 455 and str(df["date"].dtype).startswith("datetime")


def test_retrieve_returns_cited_pdf_page():
    hits = retrieve("tell the Environment Agency planned outage", load_dir(ROOT / "data" / "docs"))
    assert cite(hits[0]) == "ops_planned_outage_procedure.pdf p.2"


def test_store_and_append_only_audit(tmp_path):
    store, log = Store(tmp_path / "s"), AuditLog(tmp_path / "audit.jsonl")
    rid = store.add("requests", {"status": "pending"})
    store.update("requests", rid, status="approved")
    assert store.list("requests", status="approved")[0]["id"] == rid
    log.append("ai", "a", "p", rid)
    log.append("reviewer", "approve", "p", rid)
    lines = (tmp_path / "audit.jsonl").read_text().splitlines()
    assert [json.loads(l)["action"] for l in lines] == ["a", "approve"]
    assert len(log.read(rid)) == 2


def test_cache_replay_serves_recorded_reply_and_refuses_unknown(tmp_path):
    calls = []
    inner = MockClient(lambda s, u: calls.append(u) or "pong", model="real-model")
    cache = Cache(tmp_path / "c.jsonl", "read_write")
    CachedClient(inner, cache).complete("sys", "ping")
    replay = CachedClient(inner, Cache(tmp_path / "c.jsonl", "replay"))
    assert replay.complete("sys", "ping").text == "pong"
    assert len(calls) == 1                                  # second answer came from disk
    with pytest.raises(LookupError):
        replay.complete("sys", "something new")


def test_near_duplicates_group_and_keyword_label_falls_back():
    from kit.core.classify import group_near_duplicates, keyword_label
    groups = group_near_duplicates(["Cannot log in to SAP since the password reset",
                                    "Still cannot log in to SAP after the password reset",
                                    "Invoice overdue, please pay"])
    assert groups[0] == groups[1] != groups[2]
    assert keyword_label("nothing relevant here", {"it": ["sap"]}) == ("other", 0.4)

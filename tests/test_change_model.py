# Change register: rules, derived RAG and seed coverage. Offline; dates fixed so results never drift.
# AUTHORSHIP: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit)
from datetime import date

import pytest
from pydantic import ValidationError

from kit.change.model import ChangeRequest, config, first_stage, overdue, priority_for, rag
from kit.change.seed import build, seed

TODAY = date(2026, 12, 10)


def test_form_rejects_missing_fields():
    with pytest.raises(ValidationError):
        ChangeRequest(id="X", title="Short title here", requester="A", work_area="IT", type="change",
                      impact="low", urgency="low", created_at=TODAY)           # no description


def test_form_rejects_values_outside_lists():
    with pytest.raises(ValidationError):
        ChangeRequest(id="X", title="A valid title", description="A description long enough to pass.",
                      requester="A", work_area="Finance", type="change", impact="low", urgency="low",
                      created_at=TODAY)


def test_priority_matrix():
    assert priority_for("high", "low") == "medium" and priority_for("low", "low") == "low"


def test_seed_covers_every_stage_area_and_type():
    crs = build(TODAY)
    cfg = config()
    assert {c.stage for c in crs} == set(cfg["stages"])
    assert {c.work_area for c in crs} == set(cfg["work_areas"])
    assert {c.type for c in crs} == set(cfg["types"])


def test_seed_rag_and_exceptions():
    crs = {c.id: c for c in build(TODAY)}
    rags = {i: rag(c, TODAY) for i, c in crs.items() if rag(c, TODAY)}
    assert rags == {"CR-004": "red", "CR-005": "amber", "CR-006": "red", "CR-010": "green", "CR-013": "green"}
    assert len(overdue(crs["CR-004"], TODAY)) == 2
    assert crs["CR-007"].status == "returned" and crs["CR-008"].status == "rejected"


def test_backlog_routing():
    crs = {c.id: c for c in build(TODAY)}
    assert crs["CR-009"].stage == "quarterly_tech_board"           # high technical risk escalates
    assert first_stage(crs["CR-010"]) == "change_management"       # tech debt skips the boards


def test_seed_writes_store(tmp_path):
    from kit.core.storage import Store
    store = Store(tmp_path)
    assert len(seed(store, TODAY)) == 13
    assert len(seed(store, TODAY)) == 13 and len(store.list("changes")) == 13   # re-seed replaces

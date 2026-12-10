# Archived: core tests that read the old sample data (now in archive/data).
from kit.core.config import ROOT
from kit.core.loaders import load_dir, load_table
from kit.core.retrieval import cite, retrieve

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

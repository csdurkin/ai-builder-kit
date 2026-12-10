#LOADERS.PY
#Purpose: Read any document or table a brief might hand over into one shape: Chunk (source, text, page).
#   Text: .md .txt   Documents: .pdf (page numbers kept) .docx   Tables: .csv .xlsx (rows become text chunks, or a DataFrame)
#Primary Components: Chunk, load_file, load_dir, load_table
#Optional libraries: pypdf (PDF), python-docx (Word), openpyxl and pandas (Excel, DataFrames). Each is imported
#   only when that file type is met, so a missing library breaks one format, not the kit.
#Authorship: harness sections drafted by Claude and revised by Connor; kit sections drafted by Claude; reviewed by Connor.

from __future__ import annotations

import csv
from dataclasses import dataclass
import re
from pathlib import Path

TEXT_TYPES = {".md", ".txt"}
DOC_TYPES = {".pdf", ".docx"}
TABLE_TYPES = {".csv", ".xlsx"}
SUPPORTED = TEXT_TYPES | DOC_TYPES | TABLE_TYPES


# CHUNK
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/agent.py, class Chunk, lines 46-49
# CHANGES: adds page (None when the format has no pages), so answers can cite "file p.N"
@dataclass(frozen=True)
class Chunk:
    source: str                     #File name, so the harness can check the right document was retrieved
    text: str
    page: int | None = None


# PARAGRAPHS
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/agent.py, load_chunks(), lines 77-92 (one chunk per blank-line paragraph, skipping "#" lines)
# CHANGES: split out so every format shares it; headings are kept as context on the next paragraph instead of dropped,
#          so "## Hot work" stays attached to its rule
def _paragraphs(text: str, source: str, page: int | None = None) -> list[Chunk]:
    chunks, heading = [], ""
    for para in text.split("\n\n"):
        para = para.strip()
        if not para:
            continue
        if para.startswith("#"):
            heading = para.lstrip("#").strip()
            continue
        chunks.append(Chunk(source, f"{heading}: {para}" if heading else para, page))
    return chunks


# LOAD FILE
# SOURCE: NEW (kit)
def load_file(path: str | Path) -> list[Chunk]:
    p = Path(path)
    ext = p.suffix.lower()
    if ext in TEXT_TYPES:
        return _paragraphs(p.read_text(encoding="utf-8"), p.name)
    if ext == ".pdf":
        from pypdf import PdfReader
        chunks = []
        for number, page in enumerate(PdfReader(str(p)).pages, start=1):
            text = (page.extract_text() or "").replace("\r", "")
            text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)   # PDF lines wrap mid-sentence: join single breaks, keep blank-line paragraphs
            chunks += _paragraphs(text, p.name, number)
        return chunks
    if ext == ".docx":
        import docx
        text = "\n\n".join(("# " + para.text) if para.style.name.startswith("Heading") else para.text
                           for para in docx.Document(str(p)).paragraphs)
        return _paragraphs(text, p.name)
    if ext in TABLE_TYPES:                          # each row becomes "col: value; col: value" so it can be searched
        df = load_table(p)
        return [Chunk(p.name, "; ".join(f"{c}: {v}" for c, v in row.items()), None)
                for row in df.astype(str).to_dict(orient="records")]
    raise ValueError(f"Unsupported file type {ext!r}; supported: {sorted(SUPPORTED)}")


# SAMPLE TEXT: a sample file's text without its synthetic banner line, for the page's Example buttons
# SOURCE: NEW (kit)
def sample_text(path: str | Path) -> str:
    text = read_text(path) if Path(path).suffix.lower() not in TEXT_TYPES else Path(path).read_text(encoding="utf-8")
    lines = text.splitlines()
    if lines and lines[0].startswith("[SYNTHETIC SAMPLE"):
        lines = lines[1:]
    return "\n".join(lines).strip()


# LOAD DIR
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/agent.py, load_chunks(), lines 77-92 (sorted walk of a folder)
# CHANGES: every supported type, not only .md; files whose names start with "_" or "." are skipped
def load_dir(folder: str | Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    folder = Path(folder)
    if not folder.exists():
        return chunks
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in SUPPORTED and not path.name.startswith(("_", ".")):
            chunks += load_file(path)
    return chunks


# LOAD TABLE
# SOURCE: NEW (kit)
def load_table(path: str | Path):
    """CSV or Excel to a pandas DataFrame; columns named like dates are parsed as dates."""
    import pandas as pd
    p = Path(path)
    df = pd.read_excel(p) if p.suffix.lower() == ".xlsx" else pd.read_csv(p)
    for col in df.columns:
        if "date" in str(col).lower():
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


# READ TEXT
# SOURCE: NEW (kit). Whole-document text for extraction, any supported format.
def read_text(path: str | Path) -> str:
    p = Path(path)
    if p.suffix.lower() in TEXT_TYPES:
        return p.read_text(encoding="utf-8")
    return "\n\n".join(c.text for c in load_file(p))


# CSV ROWS (no pandas)
# SOURCE: NEW (kit). For small CSVs such as ticket exports when pandas is not wanted.
def read_csv_rows(path: str | Path) -> list[dict]:
    with Path(path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))

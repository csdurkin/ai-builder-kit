#STORAGE.PY
#Purpose: Two kinds of persistence every plugin can use, with no database to install:
#   Store     current state: records grouped by kind (requests, tickets, rows), one JSON file per kind
#   AuditLog  history: an append-only JSON Lines file of who did what, when, to which record.
#             It sits BESIDE current state as an audit trail. It is not event sourcing: state is not rebuilt from it.
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# STORE
# SOURCE: PATTERN FROM csdurkin/PythonFundamentals_FlaskREST_WebForum@f14b8db
#         app.py, line 10 (threading.Lock guarding shared dictionaries) and POST /post, lines 15-65 (create a record
#         with a generated id and timestamp)
# CHANGES: records persist to JSON files per kind; adds list() with equality filters and update()
class Store:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._lock = threading.Lock()

    def _file(self, kind: str) -> Path:
        return self.folder / f"{kind}.json"

    def _read(self, kind: str) -> dict[str, dict]:
        f = self._file(kind)
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def _write(self, kind: str, data: dict[str, dict]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self._file(kind).write_text(json.dumps(data, indent=2), encoding="utf-8")

    def add(self, kind: str, record: dict) -> str:
        with self._lock:
            data = self._read(kind)
            rid = record.get("id") or uuid.uuid4().hex[:8]
            data[rid] = {**record, "id": rid, "created_at": record.get("created_at", _now())}
            self._write(kind, data)
            return rid

    def get(self, kind: str, rid: str) -> dict | None:
        return self._read(kind).get(rid)

    def list(self, kind: str, **filters) -> list[dict]:
        rows = list(self._read(kind).values())
        return [r for r in rows if all(r.get(k) == v for k, v in filters.items())]

    def update(self, kind: str, rid: str, **changes) -> dict:
        with self._lock:
            data = self._read(kind)
            if rid not in data:
                raise KeyError(f"No {kind} record {rid!r}")
            data[rid] = {**data[rid], **changes, "updated_at": _now()}
            self._write(kind, data)
            return data[rid]


# AUDIT LOG
# SOURCE: NEW (kit). The idea follows the append-only audit trail of Connor's QMUL intake platform
#         (Power Automate and SharePoint; described in his CV, not on GitHub). No code is reused.
class AuditLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def append(self, actor: str, action: str, plugin: str, subject_id: str | None = None,
               detail: dict | None = None) -> dict:
        entry = {"at": _now(), "actor": actor, "action": action, "plugin": plugin,
                 "subject_id": subject_id, "detail": detail or {}}
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:     # "a": append only; nothing is rewritten
                f.write(json.dumps(entry) + "\n")
        return entry

    def read(self, subject_id: str | None = None, limit: int | None = None) -> list[dict]:
        if not self.path.exists():
            return []
        rows = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
        if subject_id is not None:
            rows = [r for r in rows if r["subject_id"] == subject_id]
        return rows[-limit:] if limit else rows

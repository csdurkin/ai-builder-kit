#CACHE.PY
#Purpose: Cache model replies on disk, keyed by a hash of model + system + user prompt. Three modes:
#   off         every call goes to the model
#   read_write  reuse a stored reply when there is one, otherwise call and store (default)
#   replay      answer ONLY from stored replies; a miss raises an error instead of calling the network.
#               Record real replies the night before, then demo with no wifi and no key.
#Primary Components: Cache (class), CachedClient (wraps any LLMClient so callers never see the cache)
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict, replace
from pathlib import Path

from .providers import LLMClient, LLMResult


# CACHE
# SOURCE: PATTERN FROM csdurkin/WebProgramming_ExpressRedis_PokemonAPI@62b2f72
#         routes/middleware.js, cachePokemon(), line 51 (cache-aside: look up the key first, call the source on a miss,
#         store the result for next time)
# CHANGES: Python, JSON Lines file instead of Redis; key is a SHA-256 of the prompt; adds replay mode
class Cache:
    def __init__(self, path: Path, mode: str = "read_write"):
        if mode not in {"off", "read_write", "replay"}:
            raise ValueError("cache mode must be off, read_write or replay")
        self.path, self.mode = Path(path), mode
        self._lock = threading.Lock()
        self._items: dict[str, dict] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self._items[row["key"]] = row["result"]

    @staticmethod
    def key(model: str, system: str, user: str) -> str:
        return hashlib.sha256(f"{model}\x1f{system}\x1f{user}".encode()).hexdigest()

    def get(self, key: str) -> LLMResult | None:
        row = self._items.get(key)
        return LLMResult(**row) if row else None

    def put(self, key: str, result: LLMResult) -> None:
        with self._lock:
            self._items[key] = asdict(result)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "result": asdict(result)}) + "\n")


# CACHED CLIENT
# SOURCE: NEW (kit). Same complete() contract as LLMClient in providers.py, so it can stand in for any client.
class CachedClient:
    def __init__(self, inner: LLMClient, cache: Cache):
        self.inner, self.cache = inner, cache
        self.model = inner.model

    def complete(self, system: str, user: str, max_tokens: int = 1024) -> LLMResult:
        if self.cache.mode == "off":
            return self.inner.complete(system, user, max_tokens)
        k = self.cache.key(self.model, system, user)
        hit = self.cache.get(k)
        if hit is not None:
            return replace(hit, latency_s=0.0)       # a cached reply costs no time; tokens kept for cost reporting
        if self.cache.mode == "replay":
            raise LookupError(f"Replay mode: no recorded reply for this prompt on {self.model}")
        result = self.inner.complete(system, user, max_tokens)
        if not result.filtered:
            self.cache.put(k, result)
        return result

#GROUNDING.PY
#Purpose: Check that a quote the model says it took from a document really is there, allowing for small
#   differences (case, spacing, punctuation, a dropped word). A citation that fails this check is flagged.
#Primary Components: quote_score (0 to 1), is_grounded (best match across chunks)
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

import re
from difflib import SequenceMatcher

from .loaders import Chunk


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s£%.]", " ", text.lower())).strip()


# QUOTE SCORE
# SOURCE: PATTERN FROM csdurkin/Algorithms_DynamicProgramming_SmithWaterman@1b3705a
#         dynprog.cpp, SW_bottomUp(), line 13 (local alignment: find the best-matching stretch of one string inside another)
#         Coursework; the C++ may sit on course scaffolding. No code is reused.
# CHANGES: Python standard library difflib instead of a hand-built scoring matrix; score = matched characters
#          in the best local window divided by the quote's length
def quote_score(quote: str, source_text: str) -> float:
    q, s = _norm(quote), _norm(source_text)
    if not q:
        return 0.0
    if q in s:
        return 1.0
    best = 0.0
    window = len(q)
    step = max(1, window // 4)
    for start in range(0, max(1, len(s) - window + 1), step):     # slide a quote-sized window along the source
        piece = s[start:start + window + window // 5]
        m = SequenceMatcher(None, q, piece, autojunk=False)
        best = max(best, sum(b.size for b in m.get_matching_blocks()) / len(q))
        if best >= 0.99:
            break
    return round(best, 3)


# IS GROUNDED
# SOURCE: NEW (kit)
def is_grounded(quote: str, chunks: list[Chunk], threshold: float = 0.85) -> tuple[bool, Chunk | None]:
    best_score, best_chunk = 0.0, None
    for chunk in chunks:
        score = quote_score(quote, chunk.text)
        if score > best_score:
            best_score, best_chunk = score, chunk
    return best_score >= threshold, best_chunk

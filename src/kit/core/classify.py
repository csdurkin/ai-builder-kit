#CLASSIFY.PY
#Purpose: Put a piece of text into one of a fixed set of labels, with a confidence, and group near-duplicate texts.
#   Shared by every plugin that sorts things: inbox triage (route a message), comment themes (code a comment),
#   workflow (category of a request). A label outside the set becomes the fallback label with confidence 0, so a
#   person sees it in the review queue instead of a made-up category reaching a team.
#Primary Components: classify, keyword_label (offline mocks), signature, group_near_duplicates
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

from .retrieval import tokenise
from .structured import generate

if TYPE_CHECKING:
    from .plugin import Context

TEXT_MARK = "Text:\n"          # mocks find the text after this line


class Labelled(BaseModel):
    label: str
    confidence: float = 0.5
    reason: str | None = None


# CLASSIFY
# SOURCE: NEW (kit). One model call through structured.generate(); the label set and its meanings go in the prompt.
def classify(ctx: "Context", text: str, labels: dict[str, str], task: str, fallback: str = "other") -> Labelled:
    """labels maps each allowed label to a one-line meaning. Returns the label, a 0 to 1 confidence and a reason."""
    menu = "\n".join(f"- {k}: {v}" for k, v in labels.items())
    system = (f"{task} Choose exactly one label from the list. If none fits, use {fallback!r}. "
              "Give a confidence from 0 to 1 and a reason of at most 12 words. Use only what the text says.")
    reply, _ = generate(ctx, system, f"Labels:\n{menu}\n\n{TEXT_MARK}{text}", Labelled, max_tokens=200)
    if reply.label not in labels and reply.label != fallback:
        return Labelled(label=fallback, confidence=0.0, reason=f"model gave unknown label {reply.label!r}")
    return reply


# KEYWORD LABEL: what the offline mock answers
# SOURCE: NEW (kit). The label whose keywords appear most often wins; ties go to the earlier label, none to fallback.
def keyword_label(text: str, keywords: dict[str, list[str]], fallback: str = "other") -> tuple[str, float]:
    low = text.lower()
    hits = {label: sum(low.count(w) for w in words) for label, words in keywords.items()}
    best = max(hits, key=lambda k: hits[k]) if hits else fallback
    if not hits or hits[best] == 0:
        return fallback, 0.4
    return best, 0.9 if hits[best] >= 2 else 0.65


def mock_text(user: str) -> str:
    """The text a classify() prompt carries, for mock_reply functions."""
    return user.split(TEXT_MARK, 1)[-1]


# SIGNATURE AND NEAR-DUPLICATE GROUPING
# SOURCE: PATTERN FROM csdurkin/DataStructures_AnagramHashMap@e31742c
#         Anagrams.java, myHashCode(), line 109 (a key that ignores letter order, so every anagram lands in one bucket)
# CHANGES: Python; the key is the set of content words, so word order, case and stop words do not matter; texts whose
#          word sets overlap by at least `threshold` (Jaccard) join the same group, so near-duplicates group too
def signature(text: str) -> frozenset[str]:
    return frozenset(tokenise(text))


def group_near_duplicates(texts: list[str], threshold: float = 0.6) -> list[int]:
    """Group number for each text; texts in one group say nearly the same thing. Groups number from 1."""
    reps: list[frozenset[str]] = []
    groups = []
    for t in texts:
        sig = signature(t)
        for i, rep in enumerate(reps):
            union = sig | rep
            if union and len(sig & rep) / len(union) >= threshold:
                groups.append(i + 1)
                break
        else:
            reps.append(sig)
            groups.append(len(reps))
    return groups

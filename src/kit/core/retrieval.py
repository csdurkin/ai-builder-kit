#RETRIEVAL.PY
#Purpose: Keyword search over loaded chunks, with citations. Works with no key and no network.
#Primary Components:
#   tokenise, retrieve            (harness agent.py, unchanged logic)
#   retrieve_scored, split_query  (harness viewer branch: why each chunk won or lost; shown in the UI)
#   cite, format_context          (new: "file p.N" citations and the context block sent to the model)
#Used by: plugins that answer from documents (ask_docs), extract on long documents, workflow policy checks
#Authorship: harness sections drafted by Claude and revised by Connor; kit sections drafted by Claude; reviewed by Connor.

from __future__ import annotations

import re

from .loaders import Chunk
from .stopwords import ENGLISH_STOP_WORDS

# CONSTANTS
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/agent.py, lines 23 and 36-37
# CHANGES: stop words from the local copy in stopwords.py (same 318 words, no scikit-learn); DEFAULT_K 2 -> 3,
#          because policy answers often span two paragraphs. The Strunk parity test passes k=2 explicitly.
_STOPWORDS = ENGLISH_STOP_WORDS
DEFAULT_K = 3
DEFAULT_MIN_OVERLAP = 2


#  TOKENISE
# SOURCE: REUSED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/agent.py, tokenise(), lines 69-70
    #Purpose: Turn text into a set of meaningful lowercase words with no stop words
    #Regular Expression r"[a-z0-9£]+": one or more lowercase letters, digits or pound signs in a row
def tokenise(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9£]+", text.lower()) if word not in _STOPWORDS}


#  RETRIEVE
# SOURCE: REUSED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/agent.py, retrieve(), lines 95-111
    #Purpose: Find and rank chunks that best match a question by counting shared keywords
    #Note: top-k is a standard RAG term for this setting
def retrieve(question: str, chunks: list[Chunk], k: int = DEFAULT_K, min_overlap: int = DEFAULT_MIN_OVERLAP) -> list[Chunk]:
    q_tokenised = tokenise(question)
    top_matches = []                                             #(score, chunk) pairs

    for chunk in chunks:
        chunk_tokenised = tokenise(chunk.text)
        score = len(q_tokenised & chunk_tokenised)              #Count overlapped words in each set
        if score >= min_overlap:                                #Weak matches are dropped
            top_matches.append((score, chunk))

    top_matches.sort(key=lambda pair: pair[0], reverse=True)    #Best matches first; stable sort keeps file order on ties

    return [chunk for score, chunk in top_matches[:k]]


#  RETRIEVE SCORED
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
#         api/retrieval.py, retrieve_scored(), lines 38-75 (feat/results-viewer branch)
# CHANGES: no titles argument (title replaced by the citation, "file p.N"); returns only the top `limit` rows for the UI
    #Purpose: Score every chunk and return them best first, marking which were sent to the model and which tied
def retrieve_scored(question: str, chunks: list[Chunk], k: int = DEFAULT_K, min_overlap: int = DEFAULT_MIN_OVERLAP,
                    limit: int = 10) -> list[dict]:
    q_tokenised = tokenise(question)

    scored = []
    for chunk in chunks:
        scored.append((q_tokenised & tokenise(chunk.text), chunk))
    scored.sort(key=lambda pair: len(pair[0]), reverse=True)    #Same stable sort as retrieve()

    rows = []
    for position, (matched, chunk) in enumerate(scored):
        score = len(matched)
        rows.append({
            "rank": position + 1,
            "source": cite(chunk),
            "text": chunk.text,
            "matched": sorted(matched),
            "overlap": score,
            "sent": position < k and score >= min_overlap,
            "tie": False,
        })
    for row in rows:                                            #A tie: same overlap, opposite side of the "sent" line
        if row["overlap"] < min_overlap:
            continue
        row["tie"] = any(o["overlap"] == row["overlap"] and o["sent"] != row["sent"] for o in rows)
    return rows[:limit]


#  SPLIT QUERY
# SOURCE: REUSED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
#         api/retrieval.py, split_query(), lines 90-94 (feat/results-viewer branch)
    #Purpose: Show which question words retrieval used and which it threw away as stop words
def split_query(question: str) -> dict:
    words = re.findall(r"[a-z0-9£]+", question.lower())
    kept = tokenise(question)
    dropped = {word for word in words if word in _STOPWORDS}
    return {"kept": sorted(kept), "dropped": sorted(dropped)}


#  CITE
# SOURCE: NEW (kit)
def cite(chunk: Chunk) -> str:
    return f"{chunk.source} p.{chunk.page}" if chunk.page else chunk.source


#  FORMAT CONTEXT
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/agent.py, RagAgent.answer(), line 123 (label each chunk with its file; "(none)" if nothing matched)
# CHANGES: label carries the page when there is one
def format_context(chunks: list[Chunk]) -> str:
    return "\n".join(f"[{cite(c)}] {c.text}" for c in chunks) or "(none)"

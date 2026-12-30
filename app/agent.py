"""Knowledge answer agent: one question, one retrieval, one grounded answer with sources.

Loop: scope from the principal -> hybrid search -> choose the best sentence from the top hit -> mask -> reply.
The answer is only ever built from chunks the principal is cleared to read. If nothing cleared matches,
the agent says so and returns no sources (deny by default). It never widens its scope from the question.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.config import Settings
from app.ingestion import mask_sensitive
from app.llm import Embedder
from app.store import Store, terms
from app.tools import Principal, search

NO_SOURCE_ANSWER = "No document you are cleared to read answers this question."
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")  # wrapped source lines are joined first, so only punctuation splits


@dataclass
class Answer:
    answer: str
    grounded: bool
    sources: list[dict[str, Any]] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)


class KnowledgeAgent:
    def __init__(self, store: Store, embedder: Embedder, settings: Settings) -> None:
        self._store = store
        self._embedder = embedder
        self._settings = settings

    def answer(self, principal: Principal, collection_id: str, question: str) -> Answer:
        trace: list[str] = []
        result = search(self._store, self._embedder, self._settings, principal, collection_id, question, top_k=3)
        hits = result["hits"]
        trace.append(f"retrieved:{len(hits)}")
        best_hit, best_sentences, best_overlap = None, [], 0
        for hit in hits:
            sentences, overlap = select_sentences(question, hit["content"])
            if overlap > best_overlap:
                best_hit, best_sentences, best_overlap = hit, sentences, overlap
        # Vector search always returns its nearest chunks, so relevance is checked here: the answer must
        # share at least two query terms (or all of them for a one-term question) with a cleared sentence.
        needed = min(2, len(set(terms(question))))
        if best_hit is None or best_overlap < needed:
            trace.append("deny:no_cleared_source")
            return Answer(answer=NO_SOURCE_ANSWER, grounded=False, trace=trace)

        trace.append(f"sentence_from:{best_hit['chunk_id']}")
        sources = [
            {"citation": h["citation"], "file_name": h["file_name"], "chunk_id": h["chunk_id"],
             "classification": h["classification"], "score": h["score"]}
            for h in hits
        ]
        return Answer(
            answer=mask_sensitive(f"{' '.join(best_sentences)} (source: {best_hit['citation']})"),
            grounded=True, sources=sources, trace=trace,
        )


def select_sentences(question: str, content: str, limit: int = 2) -> tuple[list[str], int]:
    """Extractive pick: the sentences with the most query-term overlap (ties all kept, up to limit), in document order.

    Returns (sentences, overlap). Overlap 0 means no sentence shares a query term.
    """
    wanted = set(terms(question))
    flat = " ".join(content.split())
    sentences = [s.strip() for s in SENTENCE_SPLIT.split(flat) if s.strip()]
    scores = [len(wanted & set(terms(s))) for s in sentences]
    best = max(scores, default=0)
    if best == 0:
        return [], 0
    chosen = [s for s, sc in zip(sentences, scores) if sc == best][:limit]
    return chosen, best

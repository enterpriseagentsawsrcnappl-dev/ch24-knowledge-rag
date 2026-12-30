"""Tools: the only place domain side effects happen. The REST routes and the MCP tools both call these.

Scope comes from the verified principal (tenant and roles from gateway headers), never from the
request body or model output. Deny by default: a missing permission returns 403, and a principal
with no clearance-carrying role sees no chunks at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.config import Settings
from app.errors import AppError
from app.ingestion import LEVELS, RANK, ingest_document, ingest_source, mask_sensitive, build_source
from app.llm import Embedder
from app.store import Store

# Coarse permissions per role (RBAC). Clearance is the highest classification the role may retrieve.
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "knowledge_owner": frozenset({"knowledge:read", "knowledge:write"}),
    "employee": frozenset({"knowledge:read"}),
    "data_governance": frozenset({"knowledge:read", "governance:read"}),
}
ROLE_CLEARANCE: dict[str, str] = {
    "knowledge_owner": "confidential",
    "employee": "internal",
    "data_governance": "confidential",
}


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    principal_id: str
    roles: tuple[str, ...]


def permissions_for(roles: tuple[str, ...]) -> frozenset[str]:
    out: set[str] = set()
    for role in roles:
        out |= ROLE_PERMISSIONS.get(role, frozenset())
    return frozenset(out)


def allowed_classifications(roles: tuple[str, ...]) -> list[str]:
    """Classifications the principal may retrieve, from the most privileged role held. Empty means deny."""
    ranks = [RANK[ROLE_CLEARANCE[r]] for r in roles if r in ROLE_CLEARANCE]
    if not ranks:
        return []
    return [name for name in LEVELS if RANK[name] <= max(ranks)]


def require(principal: Principal, permission: str) -> None:
    if permission not in permissions_for(principal.roles):
        raise AppError(403, "FORBIDDEN", f"Missing permission {permission}")


def _collection_or_404(store: Store, principal: Principal, collection_id: str) -> dict[str, Any]:
    collection = store.get_collection(principal.tenant_id, collection_id)
    if collection is None:
        raise AppError(404, "NOT_FOUND", "Collection not found")
    return collection


# ---- collections and documents ---------------------------------------------
def create_collection(store: Store, settings: Settings, principal: Principal, name: str) -> dict[str, Any]:
    require(principal, "knowledge:write")
    row = store.create_collection(principal.tenant_id, name, settings.embedding_dimensions)
    if row is None:
        raise AppError(409, "CONFLICT", f"A collection named '{name}' already exists")
    return row


def list_collections(store: Store, principal: Principal) -> list[dict[str, Any]]:
    require(principal, "knowledge:read")
    return store.list_collections(principal.tenant_id)


def list_documents(store: Store, principal: Principal, collection_id: str) -> list[dict[str, Any]]:
    require(principal, "knowledge:read")
    _collection_or_404(store, principal, collection_id)
    return store.list_documents(principal.tenant_id, collection_id)


def get_document(store: Store, principal: Principal, document_id: str) -> dict[str, Any]:
    require(principal, "knowledge:read")
    doc = store.get_document(principal.tenant_id, document_id)
    if doc is None:
        raise AppError(404, "NOT_FOUND", "Document not found")
    return doc


def upload_document(store: Store, embedder: Embedder, settings: Settings, principal: Principal,
                    collection_id: str, file_name: str, data: bytes) -> tuple[dict[str, Any], bool]:
    require(principal, "knowledge:write")
    return ingest_document(store, embedder, settings, tenant_id=principal.tenant_id,
                           actor_id=principal.principal_id, collection_id=collection_id,
                           file_name=file_name, data=data)


def scan_source(store: Store, embedder: Embedder, settings: Settings, principal: Principal,
                collection_id: str, prefix: str) -> list[dict[str, Any]]:
    require(principal, "knowledge:write")
    _collection_or_404(store, principal, collection_id)
    source = build_source(settings)
    if source is None:
        raise AppError(503, "SOURCE_NOT_CONFIGURED", "Set KNOWLEDGE_LOCAL_SOURCE_ROOT or KNOWLEDGE_S3_BUCKET")
    return ingest_source(store, embedder, settings, source, tenant_id=principal.tenant_id,
                         actor_id=principal.principal_id, collection_id=collection_id, prefix=prefix)


def delete_document(store: Store, principal: Principal, document_id: str) -> dict[str, Any]:
    """Tombstone: chunks are removed and the document stays visible as deleted."""
    require(principal, "knowledge:write")
    doc = store.tombstone_document(principal.tenant_id, document_id)
    if doc is None:
        raise AppError(404, "NOT_FOUND", "Document not found")
    return doc


def classification_summary(store: Store, principal: Principal, collection_id: str) -> dict[str, Any]:
    require(principal, "governance:read")
    _collection_or_404(store, principal, collection_id)
    docs = store.list_documents(principal.tenant_id, collection_id)
    by_doc: dict[str, int] = {}
    for d in docs:
        if d["status"] == "ready" and d["classification"]:
            by_doc[d["classification"]] = by_doc.get(d["classification"], 0) + 1
    return {
        "collection_id": collection_id,
        "documents_by_level": by_doc,
        "chunks_by_level": store.classification_counts(principal.tenant_id, collection_id),
        "levels": list(LEVELS),
    }


# ---- retrieval --------------------------------------------------------------
def fuse_rrf(vector_rows: list[dict[str, Any]], lexical_rows: list[dict[str, Any]], top_k: int,
             rrf_k: int = 60) -> list[dict[str, Any]]:
    """Reciprocal rank fusion: score = sum(1 / (rrf_k + rank)) over each list that returned the chunk."""
    merged: dict[str, dict[str, Any]] = {}

    def entry_for(row: dict[str, Any]) -> dict[str, Any]:
        return merged.setdefault(str(row["chunk_id"]), {**row, "vector_score": 0.0, "lexical_score": 0.0, "_rrf": 0.0})

    for rank, row in enumerate(vector_rows, start=1):
        entry = entry_for(row)
        entry["vector_score"] = float(row["vector_score"])
        entry["_rrf"] += 1.0 / (rrf_k + rank)
    for rank, row in enumerate(lexical_rows, start=1):
        entry = entry_for(row)
        entry["lexical_score"] = float(row["lexical_score"])
        entry["_rrf"] += 1.0 / (rrf_k + rank)

    ranked = sorted(merged.values(), key=lambda e: (-e["_rrf"], e["file_name"], e["chunk_index"]))[:top_k]
    return [
        {
            "chunk_id": str(e["chunk_id"]),
            "document_id": str(e["document_id"]),
            "file_name": e["file_name"],
            "chunk_index": e["chunk_index"],
            "page": e.get("page"),
            "section": e.get("section"),
            "score": round(e["_rrf"], 6),
            "vector_score": round(e["vector_score"], 6),
            "lexical_score": round(e["lexical_score"], 6),
            "content": e["content"],
            "classification": e["classification"],
            "citation": citation(e["file_name"], e.get("page"), e.get("section")),
        }
        for e in ranked
    ]


def citation(file_name: str, page: int | None, section: str | None) -> str:
    out = file_name
    if page is not None:
        out += f", p.{page}"
    if section:
        out += f" § {section}"
    return out


def search(store: Store, embedder: Embedder, settings: Settings, principal: Principal, collection_id: str,
           query: str, top_k: int = 5, classification: str | None = None) -> dict[str, Any]:
    """Hybrid retrieval. Clearance filters run in the store, before ranking; the fusion is the last step."""
    require(principal, "knowledge:read")
    _collection_or_404(store, principal, collection_id)
    allowed = allowed_classifications(principal.roles)
    if classification is not None:
        allowed = [c for c in allowed if c == classification]  # a filter can only narrow the scope
    if not allowed:
        return {"query": mask_sensitive(query), "retrieval": "hybrid-rrf", "hits": []}

    limit = max(top_k, top_k * settings.candidate_multiplier)
    query_vector = embedder.embed_query(query)
    vector_rows = store.vector_search(principal.tenant_id, collection_id, allowed, query_vector, limit)
    lexical_rows = store.lexical_search(principal.tenant_id, collection_id, allowed, query, limit)
    hits = fuse_rrf(vector_rows, lexical_rows, top_k, settings.rrf_k)
    hits = [h for h in hits if h["classification"] in allowed]  # defence in depth; the store already filtered
    return {"query": mask_sensitive(query), "retrieval": "hybrid-rrf", "hits": hits}


def evaluate_recall(store: Store, embedder: Embedder, settings: Settings, principal: Principal,
                    collection_id: str, questions: list[dict[str, str]], k: int) -> dict[str, Any]:
    """Recall@k on a labelled question set, scored for the caller's clearance.

    A question whose expected document is above the caller's clearance is out of scope and is not
    counted. The target is a placeholder: it is read from settings and stays unset until agreed.
    """
    require(principal, "knowledge:read")
    _collection_or_404(store, principal, collection_id)
    allowed = allowed_classifications(principal.roles)
    scored, found, out_of_scope = 0, 0, 0
    for item in questions:
        if item["expected_classification"] not in allowed:
            out_of_scope += 1
            continue
        scored += 1
        result = search(store, embedder, settings, principal, collection_id, item["question"], top_k=k)
        if any(h["file_name"] == item["expected_file"] for h in result["hits"]):
            found += 1
    recall = round(found / scored, 4) if scored else None
    target = settings.retrieval_recall_target
    return {
        "k": k,
        "questions_scored": scored,
        "questions_out_of_scope": out_of_scope,
        "questions_found": found,
        "recall_at_k": recall,
        "target": target,
        "meets_target": None if (target is None or recall is None) else recall >= target,
        "target_status": "not set: agree the target with the knowledge owner before build (PRD section 8)"
        if target is None else "configured",
    }

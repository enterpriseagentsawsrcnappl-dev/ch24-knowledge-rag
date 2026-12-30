"""Knowledge store. MemoryStore for unit tests and the offline demo; PostgresStore for the compose stack.

PostgresStore uses pgvector (cosine distance, HNSW index) for vector search and a generated
tsvector column with a GIN index for full-text search. Both stores apply the tenant, collection,
status and classification filters in the query, before ranking, so a chunk the caller may not
see is never a candidate. MemoryStore applies the same filters in Python.

Scoring differs between the two stores (MemoryStore uses term coverage, PostgresStore uses
ts_rank_cd and English stemming); both use OR semantics over the query terms, so recall numbers from the two stores are not comparable.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Protocol

from app.config import Settings

TOKEN_RE = re.compile(r"[a-z0-9]+")
DEAD_STATUSES = ("deleted", "failed")  # a failed or deleted document is not live, so the same bytes can be retried
STOPWORDS = frozenset(
    ("a an and are as at be by for from has have in is it its of on or that the this to was were will with "
     "how what when where which who why can could do does should must i my we our you your many much").split()
)


def terms(text: str) -> list[str]:
    """Lower-case terms without stopwords, with a minimal plural stemmer for the in-memory search."""
    out = []
    for token in TOKEN_RE.findall(text.lower()):
        if token in STOPWORDS:
            continue
        if len(token) > 3 and token.endswith("s"):
            token = token[:-1]
        out.append(token)
    return out


def vector_literal(vec: list[float]) -> str:
    """pgvector text input format, e.g. [0.10000000,0.20000000]."""
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"


class Store(Protocol):
    def create_collection(self, tenant_id: str, name: str, dimensions: int) -> dict[str, Any] | None: ...
    def list_collections(self, tenant_id: str) -> list[dict[str, Any]]: ...
    def get_collection(self, tenant_id: str, collection_id: str) -> dict[str, Any] | None: ...
    def find_live_document(self, tenant_id: str, collection_id: str, checksum: str) -> dict[str, Any] | None: ...
    def insert_document(self, doc: dict[str, Any]) -> dict[str, Any] | None: ...
    def update_document(self, tenant_id: str, doc_id: str, fields: dict[str, Any]) -> dict[str, Any] | None: ...
    def get_document(self, tenant_id: str, doc_id: str) -> dict[str, Any] | None: ...
    def list_documents(self, tenant_id: str, collection_id: str) -> list[dict[str, Any]]: ...
    def replace_chunks(self, tenant_id: str, doc_id: str, chunks: list[dict[str, Any]]) -> None: ...
    def tombstone_document(self, tenant_id: str, doc_id: str) -> dict[str, Any] | None: ...
    def classification_counts(self, tenant_id: str, collection_id: str) -> dict[str, int]: ...
    def vector_search(self, tenant_id: str, collection_id: str, allowed: list[str], query_vector: list[float],
                      limit: int) -> list[dict[str, Any]]: ...
    def lexical_search(self, tenant_id: str, collection_id: str, allowed: list[str], query: str,
                       limit: int) -> list[dict[str, Any]]: ...


def _now() -> datetime:
    return datetime.now(timezone.utc)


class MemoryStore:
    def __init__(self, dimensions: int = 256) -> None:
        self.dimensions = dimensions
        self._collections: dict[str, dict[str, Any]] = {}
        self._documents: dict[str, dict[str, Any]] = {}
        self._chunks: dict[str, dict[str, Any]] = {}

    # ---- collections -------------------------------------------------------
    def create_collection(self, tenant_id: str, name: str, dimensions: int) -> dict[str, Any] | None:
        if any(c["tenant_id"] == tenant_id and c["name"] == name for c in self._collections.values()):
            return None
        cid = str(uuid.uuid4())
        self._collections[cid] = {"id": cid, "tenant_id": tenant_id, "name": name,
                                  "embedding_dimensions": dimensions, "created_at": _now()}
        return dict(self._collections[cid])

    def list_collections(self, tenant_id: str) -> list[dict[str, Any]]:
        out = []
        for c in sorted(self._collections.values(), key=lambda c: (c["created_at"], c["name"])):
            if c["tenant_id"] != tenant_id:
                continue
            docs = [d for d in self._documents.values() if d["collection_id"] == c["id"] and d["status"] != "deleted"]
            chunks = [k for k in self._chunks.values() if k["collection_id"] == c["id"]]
            out.append({**c, "document_count": len(docs), "chunk_count": len(chunks)})
        return out

    def get_collection(self, tenant_id: str, collection_id: str) -> dict[str, Any] | None:
        for row in self.list_collections(tenant_id):
            if row["id"] == collection_id:
                return row
        return None

    # ---- documents ---------------------------------------------------------
    def find_live_document(self, tenant_id: str, collection_id: str, checksum: str) -> dict[str, Any] | None:
        for d in self._documents.values():
            if (d["tenant_id"] == tenant_id and d["collection_id"] == collection_id
                    and d["checksum_sha256"] == checksum and d["status"] not in DEAD_STATUSES):
                return dict(d)
        return None

    def insert_document(self, doc: dict[str, Any]) -> dict[str, Any] | None:
        if self.find_live_document(doc["tenant_id"], doc["collection_id"], doc["checksum_sha256"]):
            return None
        row = {**doc, "id": str(uuid.uuid4()), "created_at": _now(), "updated_at": _now()}
        self._documents[row["id"]] = row
        return dict(row)

    def update_document(self, tenant_id: str, doc_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        doc = self._documents.get(doc_id)
        if doc is None or doc["tenant_id"] != tenant_id:
            return None
        doc.update(fields, updated_at=_now())
        return dict(doc)

    def get_document(self, tenant_id: str, doc_id: str) -> dict[str, Any] | None:
        doc = self._documents.get(doc_id)
        if doc is None or doc["tenant_id"] != tenant_id:
            return None
        return dict(doc)

    def list_documents(self, tenant_id: str, collection_id: str) -> list[dict[str, Any]]:
        rows = [d for d in self._documents.values()
                if d["tenant_id"] == tenant_id and d["collection_id"] == collection_id]
        return [dict(d) for d in sorted(rows, key=lambda d: d["created_at"], reverse=True)]

    def replace_chunks(self, tenant_id: str, doc_id: str, chunks: list[dict[str, Any]]) -> None:
        for cid in [k for k, v in self._chunks.items() if v["document_id"] == doc_id]:
            del self._chunks[cid]
        for chunk in chunks:
            row = {**chunk, "id": str(uuid.uuid4()), "tenant_id": tenant_id, "document_id": doc_id,
                   "tokens": terms(chunk["content"])}
            self._chunks[row["id"]] = row

    def tombstone_document(self, tenant_id: str, doc_id: str) -> dict[str, Any] | None:
        doc = self.get_document(tenant_id, doc_id)
        if doc is None:
            return None
        self.replace_chunks(tenant_id, doc_id, [])
        return self.update_document(tenant_id, doc_id, {"status": "deleted", "chunk_count": 0})

    def classification_counts(self, tenant_id: str, collection_id: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        for k in self._chunks.values():
            if k["tenant_id"] == tenant_id and k["collection_id"] == collection_id:
                counts[k["classification"]] = counts.get(k["classification"], 0) + 1
        return counts

    # ---- retrieval ---------------------------------------------------------
    def _candidates(self, tenant_id: str, collection_id: str, allowed: list[str]) -> list[dict[str, Any]]:
        out = []
        for k in self._chunks.values():
            if k["tenant_id"] != tenant_id or k["collection_id"] != collection_id:
                continue
            if k["classification"] not in allowed:
                continue
            doc = self._documents.get(k["document_id"])
            if doc is None or doc["status"] != "ready":
                continue
            out.append({"chunk_id": k["id"], "document_id": k["document_id"], "file_name": doc["file_name"],
                        "chunk_index": k["chunk_index"], "page": k["page"], "section": k["section"],
                        "content": k["content"], "classification": k["classification"],
                        "embedding": k["embedding"], "tokens": k["tokens"]})
        return out

    def vector_search(self, tenant_id: str, collection_id: str, allowed: list[str], query_vector: list[float],
                      limit: int) -> list[dict[str, Any]]:
        rows = []
        for c in self._candidates(tenant_id, collection_id, allowed):
            score = sum(x * y for x, y in zip(c.pop("embedding"), query_vector))  # both L2-normalised
            c.pop("tokens")
            rows.append({**c, "vector_score": round(score, 6)})
        rows.sort(key=lambda r: r["vector_score"], reverse=True)
        return rows[:limit]

    def lexical_search(self, tenant_id: str, collection_id: str, allowed: list[str], query: str,
                       limit: int) -> list[dict[str, Any]]:
        wanted = set(terms(query))
        if not wanted:
            return []
        rows = []
        for c in self._candidates(tenant_id, collection_id, allowed):
            tokens = set(c.pop("tokens"))
            c.pop("embedding")
            matched = wanted & tokens  # OR semantics, as in the PostgreSQL to_tsquery with '|'
            if not matched:
                continue
            rows.append({**c, "lexical_score": round(len(matched) / len(wanted), 6)})
        rows.sort(key=lambda r: (-r["lexical_score"], r["file_name"], r["chunk_index"]))
        return rows[:limit]


class PostgresStore:
    """Relational store with pgvector. Creates its schema on first use (idempotent DDL)."""

    def __init__(self, database_url: str, dimensions: int) -> None:
        import psycopg
        from psycopg.rows import dict_row

        self.dimensions = dimensions
        self._conn = psycopg.connect(database_url, autocommit=True, row_factory=dict_row)
        self._conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS knowledge_collections (
              id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
              tenant_id text NOT NULL,
              name text NOT NULL,
              embedding_dimensions int NOT NULL,
              created_at timestamptz NOT NULL DEFAULT now(),
              UNIQUE (tenant_id, name))
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS knowledge_documents (
              id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
              tenant_id text NOT NULL,
              collection_id uuid NOT NULL REFERENCES knowledge_collections(id),
              file_name text NOT NULL,
              content_type text NOT NULL,
              checksum_sha256 text NOT NULL,
              size_bytes int NOT NULL,
              status text NOT NULL,
              classification text,
              chunk_count int NOT NULL DEFAULT 0,
              source_uri text,
              error text,
              steps jsonb NOT NULL DEFAULT '[]'::jsonb,
              created_by text NOT NULL,
              created_at timestamptz NOT NULL DEFAULT now(),
              updated_at timestamptz NOT NULL DEFAULT now())
            """
        )
        # Idempotency: one live document per checksum in a collection (failed and deleted rows are not live).
        self._conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS knowledge_documents_live_checksum
            ON knowledge_documents (tenant_id, collection_id, checksum_sha256) WHERE status NOT IN ('deleted', 'failed')
            """
        )
        self._conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS knowledge_chunks (
              id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
              tenant_id text NOT NULL,
              collection_id uuid NOT NULL REFERENCES knowledge_collections(id),
              document_id uuid NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
              chunk_index int NOT NULL,
              content text NOT NULL,
              section text,
              page int,
              classification text NOT NULL,
              embedding vector({int(dimensions)}) NOT NULL,
              content_tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
              metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb)
            """
        )
        self._conn.execute("CREATE INDEX IF NOT EXISTS knowledge_chunks_scope ON knowledge_chunks (tenant_id, collection_id)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS knowledge_chunks_hnsw ON knowledge_chunks USING hnsw (embedding vector_cosine_ops)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS knowledge_chunks_fts ON knowledge_chunks USING gin (content_tsv)")

    # ---- collections -------------------------------------------------------
    def create_collection(self, tenant_id: str, name: str, dimensions: int) -> dict[str, Any] | None:
        row = self._conn.execute(
            "INSERT INTO knowledge_collections (tenant_id, name, embedding_dimensions) VALUES (%s, %s, %s) "
            "ON CONFLICT (tenant_id, name) DO NOTHING RETURNING id::text AS id, tenant_id, name, "
            "embedding_dimensions, created_at",
            (tenant_id, name, dimensions),
        ).fetchone()
        return row

    def list_collections(self, tenant_id: str) -> list[dict[str, Any]]:
        return self._conn.execute(
            """
            SELECT c.id::text AS id, c.tenant_id, c.name, c.embedding_dimensions, c.created_at,
              (SELECT count(*) FROM knowledge_documents d WHERE d.collection_id = c.id AND d.status <> 'deleted') AS document_count,
              (SELECT count(*) FROM knowledge_chunks k WHERE k.collection_id = c.id) AS chunk_count
            FROM knowledge_collections c WHERE c.tenant_id = %s ORDER BY c.created_at, c.name
            """,
            (tenant_id,),
        ).fetchall()

    def get_collection(self, tenant_id: str, collection_id: str) -> dict[str, Any] | None:
        for row in self.list_collections(tenant_id):
            if row["id"] == collection_id:
                return row
        return None

    # ---- documents ---------------------------------------------------------
    _DOC_COLUMNS = ("id::text AS id, tenant_id, collection_id::text AS collection_id, file_name, content_type, "
                    "checksum_sha256, size_bytes, status, classification, chunk_count, source_uri, error, steps, "
                    "created_by, created_at, updated_at")

    def find_live_document(self, tenant_id: str, collection_id: str, checksum: str) -> dict[str, Any] | None:
        return self._conn.execute(
            f"SELECT {self._DOC_COLUMNS} FROM knowledge_documents WHERE tenant_id = %s AND collection_id = %s::uuid "
            "AND checksum_sha256 = %s AND status NOT IN ('deleted', 'failed')",
            (tenant_id, collection_id, checksum),
        ).fetchone()

    def insert_document(self, doc: dict[str, Any]) -> dict[str, Any] | None:
        from psycopg.types.json import Jsonb

        return self._conn.execute(
            "INSERT INTO knowledge_documents (tenant_id, collection_id, file_name, content_type, checksum_sha256, "
            "size_bytes, status, source_uri, created_by, steps) VALUES (%s, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (tenant_id, collection_id, checksum_sha256) WHERE status NOT IN ('deleted', 'failed') DO NOTHING "
            f"RETURNING {self._DOC_COLUMNS}",
            (doc["tenant_id"], doc["collection_id"], doc["file_name"], doc["content_type"], doc["checksum_sha256"],
             doc["size_bytes"], doc["status"], doc.get("source_uri"), doc["created_by"], Jsonb([])),
        ).fetchone()

    def update_document(self, tenant_id: str, doc_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        from psycopg.types.json import Jsonb

        allowed = {"status", "classification", "chunk_count", "error", "steps"}
        assignments = []
        values: list[Any] = []
        for key, value in fields.items():
            if key not in allowed:
                raise ValueError(f"column not updatable: {key}")
            assignments.append(f"{key} = %s")
            values.append(Jsonb(value) if key == "steps" else value)
        assignments.append("updated_at = now()")
        values += [tenant_id, doc_id]
        return self._conn.execute(
            f"UPDATE knowledge_documents SET {', '.join(assignments)} WHERE tenant_id = %s AND id = %s::uuid "
            f"RETURNING {self._DOC_COLUMNS}",
            values,
        ).fetchone()

    def get_document(self, tenant_id: str, doc_id: str) -> dict[str, Any] | None:
        return self._conn.execute(
            f"SELECT {self._DOC_COLUMNS} FROM knowledge_documents WHERE tenant_id = %s AND id = %s::uuid",
            (tenant_id, doc_id),
        ).fetchone()

    def list_documents(self, tenant_id: str, collection_id: str) -> list[dict[str, Any]]:
        return self._conn.execute(
            f"SELECT {self._DOC_COLUMNS} FROM knowledge_documents WHERE tenant_id = %s AND collection_id = %s::uuid "
            "ORDER BY created_at DESC",
            (tenant_id, collection_id),
        ).fetchall()

    def replace_chunks(self, tenant_id: str, doc_id: str, chunks: list[dict[str, Any]]) -> None:
        from psycopg.types.json import Jsonb

        with self._conn.transaction():
            self._conn.execute("DELETE FROM knowledge_chunks WHERE document_id = %s::uuid", (doc_id,))
            with self._conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO knowledge_chunks (tenant_id, collection_id, document_id, chunk_index, content, section, "
                    "page, classification, embedding, metadata) VALUES (%s, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, "
                    "%s::vector, %s)",
                    [(tenant_id, c["collection_id"], doc_id, c["chunk_index"], c["content"], c["section"], c["page"],
                      c["classification"], vector_literal(c["embedding"]), Jsonb({"chars": len(c["content"])}))
                     for c in chunks],
                )

    def tombstone_document(self, tenant_id: str, doc_id: str) -> dict[str, Any] | None:
        with self._conn.transaction():
            self._conn.execute("DELETE FROM knowledge_chunks WHERE document_id = %s::uuid AND tenant_id = %s",
                               (doc_id, tenant_id))
            return self._conn.execute(
                "UPDATE knowledge_documents SET status = 'deleted', chunk_count = 0, updated_at = now() "
                f"WHERE tenant_id = %s AND id = %s::uuid RETURNING {self._DOC_COLUMNS}",
                (tenant_id, doc_id),
            ).fetchone()

    def classification_counts(self, tenant_id: str, collection_id: str) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT classification, count(*) AS n FROM knowledge_chunks WHERE tenant_id = %s AND collection_id = %s::uuid "
            "GROUP BY classification",
            (tenant_id, collection_id),
        ).fetchall()
        return {r["classification"]: r["n"] for r in rows}

    # ---- retrieval ---------------------------------------------------------
    _SCOPE = ("k.tenant_id = %(tenant)s AND k.collection_id = %(coll)s::uuid AND d.tenant_id = %(tenant)s "
              "AND d.status = 'ready' AND k.classification = ANY(%(allowed)s)")
    _HIT = ("k.id::text AS chunk_id, k.document_id::text AS document_id, d.file_name, k.chunk_index, k.page, "
            "k.section, k.content, k.classification")

    def vector_search(self, tenant_id: str, collection_id: str, allowed: list[str], query_vector: list[float],
                      limit: int) -> list[dict[str, Any]]:
        params = {"tenant": tenant_id, "coll": collection_id, "allowed": allowed,
                  "qv": vector_literal(query_vector), "k": limit}
        return self._conn.execute(
            f"SELECT {self._HIT}, 1 - (k.embedding <=> %(qv)s::vector) AS vector_score "
            "FROM knowledge_chunks k JOIN knowledge_documents d ON d.id = k.document_id "
            f"WHERE {self._SCOPE} ORDER BY k.embedding <=> %(qv)s::vector LIMIT %(k)s",
            params,
        ).fetchall()

    def lexical_search(self, tenant_id: str, collection_id: str, allowed: list[str], query: str,
                       limit: int) -> list[dict[str, Any]]:
        # Terms are alphanumeric only (see terms()), so joining them with OR cannot inject tsquery syntax.
        tsq = " | ".join(sorted(set(terms(query))))
        if not tsq:
            return []
        params = {"tenant": tenant_id, "coll": collection_id, "allowed": allowed, "q": tsq, "k": limit}
        return self._conn.execute(
            f"SELECT {self._HIT}, ts_rank_cd(k.content_tsv, to_tsquery('english', %(q)s)) AS lexical_score "
            "FROM knowledge_chunks k JOIN knowledge_documents d ON d.id = k.document_id "
            f"WHERE {self._SCOPE} AND k.content_tsv @@ to_tsquery('english', %(q)s) "
            "ORDER BY lexical_score DESC LIMIT %(k)s",
            params,
        ).fetchall()


def build_store(settings: Settings) -> Store:
    if settings.database_url:
        return PostgresStore(settings.database_url, settings.embedding_dimensions)
    return MemoryStore(settings.embedding_dimensions)

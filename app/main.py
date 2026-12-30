"""HTTP API for the knowledge platform. Swagger UI is served at /docs, OpenAPI at /openapi.json.

The gateway sets X-Tenant-Id, X-Principal-Id and X-Roles (comma-separated). Clients never choose
their own tenant or roles in the body.
"""

from __future__ import annotations

import base64
import binascii
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, AsyncIterator, Literal

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import tools
from app.agent import KnowledgeAgent
from app.config import Settings, get_settings
from app.errors import AppError
from app.llm import Embedder, build_embedder
from app.seed import LABELLED_QUESTIONS, seed_demo
from app.store import Store, build_store
from app.tools import Principal

Level = Literal["public", "internal", "confidential", "restricted"]


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    store = build_store(settings)
    embedder = build_embedder(settings)
    seed_demo(store, embedder, settings)
    _state.update(store=store, embedder=embedder, settings=settings, agent=KnowledgeAgent(store, embedder, settings))
    from app import mcp_server

    mcp_server.bind(store, embedder, settings)
    yield


app = FastAPI(
    title="Enterprise Knowledge Ingestion and Hybrid Retrieval (ch24)",
    version="0.1.0",
    description="Ingests documents (scan, parse, normalise, classify, chunk, embed) and answers questions with "
                "hybrid retrieval. Chunks above the caller's clearance are never returned.",
    lifespan=lifespan,
)


# ---- models -----------------------------------------------------------------
class ErrorOut(BaseModel):
    code: str
    message: str


ERRORS = {401: {"model": ErrorOut}, 403: {"model": ErrorOut}, 404: {"model": ErrorOut}}


class CollectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*$",
                      description="Lower-case collection name.", examples=["company-policies"])


class CollectionOut(BaseModel):
    id: str
    name: str
    embedding_dimensions: int
    document_count: int = 0
    chunk_count: int = 0
    created_at: datetime


class DocumentIn(BaseModel):
    file_name: str = Field(min_length=1, max_length=255, examples=["hr/leave-policy.md"])
    content_base64: str = Field(min_length=1, description="The file bytes, base64 encoded.")


class StepOut(BaseModel):
    name: str
    status: str
    detail: str
    duration_ms: float


class DocumentOut(BaseModel):
    id: str
    collection_id: str
    file_name: str
    content_type: str
    checksum_sha256: str
    size_bytes: int
    status: str
    classification: Level | None = None
    chunk_count: int
    source_uri: str | None = None
    error: str | None = None
    steps: list[StepOut] = []
    created_at: datetime
    updated_at: datetime


class DocumentUploadOut(BaseModel):
    created: bool = Field(description="False when the same bytes were already ingested (idempotent replay).")
    document: DocumentOut


class ScanIn(BaseModel):
    prefix: str = Field(default="", max_length=500, description="Only objects under this key prefix are ingested.")


class ScanItemOut(BaseModel):
    key: str
    status: Literal["created", "duplicate", "failed"]
    document_id: str | None
    error: str | None


class ScanOut(BaseModel):
    items: list[ScanItemOut]


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=1000, examples=["How many days of annual leave can carry over?"])
    top_k: int = Field(default=5, ge=1, le=20)
    classification: Level | None = Field(default=None, description="Narrow the search to one level (cannot widen it).")


class HitOut(BaseModel):
    chunk_id: str
    document_id: str
    file_name: str
    chunk_index: int
    page: int | None
    section: str | None
    score: float
    vector_score: float
    lexical_score: float
    content: str
    classification: Level
    citation: str


class SearchOut(BaseModel):
    query: str
    retrieval: str
    hits: list[HitOut]


class AnswerIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class SourceOut(BaseModel):
    citation: str
    file_name: str
    chunk_id: str
    classification: Level
    score: float


class AnswerOut(BaseModel):
    answer: str
    grounded: bool
    sources: list[SourceOut]
    trace: list[str]


class ClassificationOut(BaseModel):
    collection_id: str
    documents_by_level: dict[str, int]
    chunks_by_level: dict[str, int]
    levels: list[str]


class RecallIn(BaseModel):
    collection_id: str = Field(min_length=1)
    k: int = Field(default=5, ge=1, le=20)


class RecallOut(BaseModel):
    k: int
    questions_scored: int
    questions_out_of_scope: int
    questions_found: int
    recall_at_k: float | None
    target: float | None = Field(description="Configured target, or null while it is not agreed.")
    meets_target: bool | None
    target_status: str


class BuildMetaOut(BaseModel):
    status: str
    embedding_provider: str
    embedding_model: str
    embedding_dimensions: int
    store: str
    retrieval_recall_target: float | None


_state: dict[str, Any] = {}


# ---- dependencies and error handling ----------------------------------------
def get_store() -> Store:
    return _state["store"]


def get_embedder() -> Embedder:
    return _state["embedder"]


def get_settings_dep() -> Settings:
    return _state["settings"]


def get_agent() -> KnowledgeAgent:
    return _state["agent"]


def get_principal(request: Request) -> Principal:
    """Identity from gateway headers. Missing identity is 401; roles are parsed, never trusted from a body."""
    tenant = request.headers.get("X-Tenant-Id")
    principal_id = request.headers.get("X-Principal-Id")
    if not tenant or not principal_id:
        raise AppError(401, "UNAUTHENTICATED", "X-Tenant-Id and X-Principal-Id headers are required")
    roles = tuple(r.strip() for r in request.headers.get("X-Roles", "").split(",") if r.strip())
    return Principal(tenant_id=tenant, principal_id=principal_id, roles=roles)


@app.exception_handler(AppError)
async def app_error(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {"msg": "invalid request"}
    loc = ".".join(str(p) for p in first.get("loc", []) if p != "body")
    return JSONResponse(status_code=422, content={"code": "VALIDATION_ERROR",
                                                  "message": f"{loc}: {first.get('msg', 'invalid')}".strip(": ")})


def _doc_out(row: dict[str, Any]) -> DocumentOut:
    return DocumentOut(**{**row, "steps": row.get("steps") or []})


# ---- health and meta --------------------------------------------------------
@app.get("/health/live", tags=["health"], summary="Liveness probe")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"], summary="Readiness probe", response_model=BuildMetaOut)
def ready(settings: Settings = Depends(get_settings_dep), embedder: Embedder = Depends(get_embedder)) -> BuildMetaOut:
    return BuildMetaOut(
        status="ok", embedding_provider=settings.embedding_provider, embedding_model=embedder.model_name,
        embedding_dimensions=settings.embedding_dimensions,
        store="postgres" if settings.database_url else "memory",
        retrieval_recall_target=settings.retrieval_recall_target,
    )


# ---- collections ------------------------------------------------------------
@app.post("/v1/collections", response_model=CollectionOut, status_code=201, tags=["collections"],
          summary="Create a knowledge collection", responses={**ERRORS, 409: {"model": ErrorOut}})
def create_collection(body: CollectionIn, principal: Principal = Depends(get_principal),
                      store: Store = Depends(get_store), settings: Settings = Depends(get_settings_dep)) -> CollectionOut:
    return CollectionOut(**tools.create_collection(store, settings, principal, body.name))


@app.get("/v1/collections", response_model=list[CollectionOut], tags=["collections"],
         summary="List collections the caller can read", responses=ERRORS)
def list_collections(principal: Principal = Depends(get_principal), store: Store = Depends(get_store)) -> list[CollectionOut]:
    return [CollectionOut(**c) for c in tools.list_collections(store, principal)]


# ---- documents --------------------------------------------------------------
@app.get("/v1/collections/{collection_id}/documents", response_model=list[DocumentOut], tags=["documents"],
         summary="List documents in a collection", responses=ERRORS)
def list_documents(collection_id: str, principal: Principal = Depends(get_principal),
                   store: Store = Depends(get_store)) -> list[DocumentOut]:
    return [_doc_out(d) for d in tools.list_documents(store, principal, collection_id)]


@app.post("/v1/collections/{collection_id}/documents", response_model=DocumentUploadOut, tags=["documents"],
          summary="Upload and ingest one document (PDF, DOCX or Markdown)",
          description="Returns 201 when the document is new and 200 when the same bytes were already ingested.",
          responses={**ERRORS, 413: {"model": ErrorOut}, 415: {"model": ErrorOut}, 422: {"model": ErrorOut}})
def upload_document(collection_id: str, body: DocumentIn, response: Response,
                    principal: Principal = Depends(get_principal), store: Store = Depends(get_store),
                    embedder: Embedder = Depends(get_embedder), settings: Settings = Depends(get_settings_dep),
                    ) -> DocumentUploadOut:
    if len(body.content_base64) > settings.max_upload_bytes * 4 // 3 + 4:
        raise AppError(413, "PAYLOAD_TOO_LARGE", "File exceeds the upload limit")
    try:
        data = base64.b64decode(body.content_base64, validate=True)
    except binascii.Error as exc:
        raise AppError(422, "INVALID_BASE64", "content_base64 is not valid base64") from exc
    doc, created = tools.upload_document(store, embedder, settings, principal, collection_id, body.file_name, data)
    response.status_code = 201 if created else 200
    return DocumentUploadOut(created=created, document=_doc_out(doc))


@app.post("/v1/collections/{collection_id}/scan", response_model=ScanOut, tags=["documents"],
          summary="Scan the configured source (local folder or S3) and ingest each supported object",
          description="One failed object is reported in its item and does not stop the run.",
          responses={**ERRORS, 502: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def scan_source(collection_id: str, body: ScanIn, principal: Principal = Depends(get_principal),
                store: Store = Depends(get_store), embedder: Embedder = Depends(get_embedder),
                settings: Settings = Depends(get_settings_dep)) -> ScanOut:
    return ScanOut(items=[ScanItemOut(**i) for i in tools.scan_source(store, embedder, settings, principal,
                                                                      collection_id, body.prefix)])


@app.get("/v1/documents/{document_id}", response_model=DocumentOut, tags=["documents"],
         summary="Get one document with its ingestion steps", responses=ERRORS)
def get_document(document_id: str, principal: Principal = Depends(get_principal),
                 store: Store = Depends(get_store)) -> DocumentOut:
    return _doc_out(tools.get_document(store, principal, document_id))


@app.delete("/v1/documents/{document_id}", response_model=DocumentOut, tags=["documents"],
            summary="Delete a document (tombstone: its chunks are removed)", responses=ERRORS)
def delete_document(document_id: str, principal: Principal = Depends(get_principal),
                    store: Store = Depends(get_store)) -> DocumentOut:
    return _doc_out(tools.delete_document(store, principal, document_id))


# ---- retrieval and answers --------------------------------------------------
@app.post("/v1/collections/{collection_id}/search", response_model=SearchOut, tags=["retrieval"],
          summary="Hybrid search: vector plus full text, fused with reciprocal rank fusion",
          responses=ERRORS)
def search(collection_id: str, body: SearchIn, principal: Principal = Depends(get_principal),
           store: Store = Depends(get_store), embedder: Embedder = Depends(get_embedder),
           settings: Settings = Depends(get_settings_dep)) -> SearchOut:
    result = tools.search(store, embedder, settings, principal, collection_id, body.query,
                          top_k=body.top_k, classification=body.classification)
    return SearchOut(**result)


@app.post("/v1/collections/{collection_id}/answers", response_model=AnswerOut, tags=["retrieval"],
          summary="Answer a question from cleared documents, with source references",
          responses=ERRORS)
def answer(collection_id: str, body: AnswerIn, principal: Principal = Depends(get_principal),
           agent: KnowledgeAgent = Depends(get_agent)) -> AnswerOut:
    result = agent.answer(principal, collection_id, body.question)
    return AnswerOut(answer=result.answer, grounded=result.grounded,
                     sources=[SourceOut(**s) for s in result.sources], trace=result.trace)


@app.post("/v1/evaluation/recall", response_model=RecallOut, tags=["evaluation"],
          summary="Recall@k on the labelled question set, scored for the caller's clearance",
          description="The target is a placeholder until the knowledge owner agrees it (KNOWLEDGE_RETRIEVAL_RECALL_TARGET).",
          responses=ERRORS)
def recall(body: RecallIn, principal: Principal = Depends(get_principal), store: Store = Depends(get_store),
           embedder: Embedder = Depends(get_embedder), settings: Settings = Depends(get_settings_dep)) -> RecallOut:
    return RecallOut(**tools.evaluate_recall(store, embedder, settings, principal, body.collection_id,
                                             LABELLED_QUESTIONS, body.k))


# ---- governance -------------------------------------------------------------
@app.get("/v1/collections/{collection_id}/classification", response_model=ClassificationOut, tags=["governance"],
         summary="Counts of documents and chunks per classification level (data governance)", responses=ERRORS)
def classification(collection_id: str, principal: Principal = Depends(get_principal),
                   store: Store = Depends(get_store)) -> ClassificationOut:
    return ClassificationOut(**tools.classification_summary(store, principal, collection_id))

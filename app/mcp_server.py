"""MCP server exposing the knowledge tools (Model Context Protocol, official Python SDK / FastMCP).

Run over stdio for an MCP client:  python -m app.mcp_server
The host verifies the principal (tenant_id, principal_id, roles) and passes it in each call. The model
never chooses the tenant or the roles. The MCP tools call the same functions in tools.py as the REST routes.
"""

from __future__ import annotations

import base64
from typing import Any

from mcp.server.fastmcp import FastMCP

from app import tools
from app.agent import KnowledgeAgent
from app.config import Settings, get_settings
from app.errors import AppError
from app.llm import Embedder, build_embedder
from app.store import Store, build_store

mcp = FastMCP("knowledge-rag")
_ctx: dict[str, Any] = {}


def bind(store: Store, embedder: Embedder, settings: Settings) -> None:
    _ctx.update(store=store, embedder=embedder, settings=settings, agent=KnowledgeAgent(store, embedder, settings))


def _bound() -> dict[str, Any]:
    if not _ctx:
        settings = get_settings()
        bind(build_store(settings), build_embedder(settings), settings)
    return _ctx


def _principal(tenant_id: str, principal_id: str, roles: list[str]) -> tools.Principal:
    return tools.Principal(tenant_id=tenant_id, principal_id=principal_id, roles=tuple(roles))


@mcp.tool(name="knowledge.collections")
def knowledge_collections(tenant_id: str, principal_id: str, roles: list[str]) -> list[dict[str, Any]]:
    """Collections the verified principal can read, with document and chunk counts."""
    ctx = _bound()
    rows = tools.list_collections(ctx["store"], _principal(tenant_id, principal_id, roles))
    return [{"id": r["id"], "name": r["name"], "document_count": r["document_count"]} for r in rows]


@mcp.tool(name="knowledge.search")
def knowledge_search(tenant_id: str, principal_id: str, roles: list[str], collection_id: str, query: str,
                     top_k: int = 5) -> dict[str, Any]:
    """Hybrid search (vector plus full text, reciprocal rank fusion). Only chunks the principal may read are returned."""
    ctx = _bound()
    return tools.search(ctx["store"], ctx["embedder"], ctx["settings"], _principal(tenant_id, principal_id, roles),
                        collection_id, query, top_k=max(1, min(top_k, 20)))


@mcp.tool(name="knowledge.answer")
def knowledge_answer(tenant_id: str, principal_id: str, roles: list[str], collection_id: str,
                     question: str) -> dict[str, Any]:
    """Answer a question from cleared documents, with source citations. Returns no sources when nothing cleared matches."""
    ctx = _bound()
    result = ctx["agent"].answer(_principal(tenant_id, principal_id, roles), collection_id, question)
    return {"answer": result.answer, "grounded": result.grounded, "sources": result.sources, "trace": result.trace}


@mcp.tool(name="knowledge.upload")
def knowledge_upload(tenant_id: str, principal_id: str, roles: list[str], collection_id: str, file_name: str,
                     content_base64: str) -> dict[str, Any]:
    """Ingest one document (PDF, DOCX or Markdown). Explicit write: runs only from this call, never from model text."""
    ctx = _bound()
    try:
        data = base64.b64decode(content_base64, validate=True)
    except ValueError as exc:
        raise AppError(422, "INVALID_BASE64", "content_base64 is not valid base64") from exc
    doc, created = tools.upload_document(ctx["store"], ctx["embedder"], ctx["settings"],
                                         _principal(tenant_id, principal_id, roles), collection_id, file_name, data)
    return {"created": created, "document_id": doc["id"], "status": doc["status"],
            "classification": doc.get("classification")}


if __name__ == "__main__":
    mcp.run()

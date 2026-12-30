import asyncio
import base64

import pytest

from app import mcp_server
from app.seed import DEMO_COLLECTION, DEMO_TENANT, demo_collection_id, seed_demo

EMP = {"tenant_id": DEMO_TENANT, "principal_id": "emp-1", "roles": ["employee"]}


@pytest.fixture
def bound(store, embedder, settings):
    seed_demo(store, embedder, settings)
    mcp_server.bind(store, embedder, settings)
    return store


def _call(name, args):
    result = asyncio.run(mcp_server.mcp.call_tool(name, args))
    return result[1] if isinstance(result, tuple) else result


def _collection_id(store):
    return demo_collection_id(store)


def test_mcp_server_exposes_the_four_knowledge_tools():
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert names == {"knowledge.collections", "knowledge.search", "knowledge.answer", "knowledge.upload"}


def test_mcp_search_uses_the_bound_store_and_the_principal_clearance(bound):
    args = {**EMP, "collection_id": _collection_id(bound), "query": "salary band grade 5"}
    result = _call("knowledge.search", args)
    assert all(h["classification"] in ("public", "internal") for h in result["hits"])


def test_mcp_answer_returns_sources(bound):
    args = {**EMP, "collection_id": _collection_id(bound), "question": "How many days of annual leave can carry over?"}
    result = _call("knowledge.answer", args)
    assert result["grounded"] is True and result["sources"]


def test_mcp_upload_is_an_explicit_write_and_needs_permission(bound):
    content = base64.b64encode(b"# Shift\n\nHand over at 18:00.").decode()
    args = {"tenant_id": DEMO_TENANT, "principal_id": "u", "roles": ["knowledge_owner"],
            "collection_id": _collection_id(bound), "file_name": "ops/shift.md", "content_base64": content}
    assert _call("knowledge.upload", args)["created"] is True
    with pytest.raises(Exception):
        _call("knowledge.upload", {**args, "roles": ["employee"]})


def test_mcp_collections_lists_the_demo_collection(bound):
    data = _call("knowledge.collections", EMP)
    rows = data["result"] if isinstance(data, dict) and "result" in data else data
    assert any(r["name"] == DEMO_COLLECTION for r in rows)

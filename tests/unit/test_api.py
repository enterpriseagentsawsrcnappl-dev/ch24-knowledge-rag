import base64

import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import KnowledgeAgent
from app.ingestion import LocalFolderSource
from app.seed import DEMO_COLLECTION, DEMO_TENANT, demo_collection_id, seed_demo

EMPLOYEE_H = {"X-Tenant-Id": DEMO_TENANT, "X-Principal-Id": "emp-1", "X-Roles": "employee"}
OWNER_H = {"X-Tenant-Id": DEMO_TENANT, "X-Principal-Id": "own-1", "X-Roles": "knowledge_owner"}
GOV_H = {"X-Tenant-Id": DEMO_TENANT, "X-Principal-Id": "gov-1", "X-Roles": "data_governance"}


@pytest.fixture
def client(store, embedder, settings):
    seed_demo(store, embedder, settings)
    main._state.update(store=store, embedder=embedder, settings=settings,
                       agent=KnowledgeAgent(store, embedder, settings))
    return TestClient(main.app)


@pytest.fixture
def collection_id(store):
    return demo_collection_id(store)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_health_and_readiness_report_the_build(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    ready = client.get("/health/ready").json()
    assert ready["store"] == "memory" and ready["embedding_dimensions"] == 256
    assert ready["retrieval_recall_target"] is None


def test_missing_identity_headers_are_unauthenticated(client):
    r = client.get("/v1/collections")
    assert r.status_code == 401 and r.json()["code"] == "UNAUTHENTICATED"


def test_unknown_role_without_permissions_is_forbidden_on_reads_and_writes(client):
    h = {"X-Tenant-Id": DEMO_TENANT, "X-Principal-Id": "x", "X-Roles": "contractor"}
    assert client.post("/v1/collections", json={"name": "new"}, headers=h).status_code == 403
    assert client.get("/v1/collections", headers=h).status_code == 403


def test_list_collections_shows_counts(client):
    rows = client.get("/v1/collections", headers=EMPLOYEE_H).json()
    demo = next(r for r in rows if r["name"] == DEMO_COLLECTION)
    assert demo["document_count"] == 6 and demo["chunk_count"] > 0


def test_create_collection_then_conflict(client):
    created = client.post("/v1/collections", json={"name": "hr-2027"}, headers=OWNER_H)
    assert created.status_code == 201 and created.json()["name"] == "hr-2027"
    again = client.post("/v1/collections", json={"name": "hr-2027"}, headers=OWNER_H)
    assert again.status_code == 409 and again.json()["code"] == "CONFLICT"


def test_collection_name_validation_uses_the_error_envelope(client):
    r = client.post("/v1/collections", json={"name": "Bad Name!"}, headers=OWNER_H)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


def test_upload_returns_201_then_200_for_an_identical_replay(client, collection_id):
    body = {"file_name": "ops/runbook.md", "content_base64": b64(b"# Runbook\n\nRestart the queue worker.")}
    first = client.post(f"/v1/collections/{collection_id}/documents", json=body, headers=OWNER_H)
    assert first.status_code == 201 and first.json()["created"] is True
    assert first.json()["document"]["status"] == "ready"
    replay = client.post(f"/v1/collections/{collection_id}/documents", json=body, headers=OWNER_H)
    assert replay.status_code == 200 and replay.json()["created"] is False
    assert replay.json()["document"]["id"] == first.json()["document"]["id"]


def test_upload_rejects_bad_base64_and_unsupported_types(client, collection_id):
    bad = client.post(f"/v1/collections/{collection_id}/documents",
                      json={"file_name": "a.md", "content_base64": "%%%"}, headers=OWNER_H)
    assert bad.status_code == 422 and bad.json()["code"] == "INVALID_BASE64"
    exe = client.post(f"/v1/collections/{collection_id}/documents",
                      json={"file_name": "a.exe", "content_base64": b64(b"abc")}, headers=OWNER_H)
    assert exe.status_code == 415 and exe.json()["code"] == "UNSUPPORTED_MEDIA_TYPE"


def test_upload_rejects_oversize_payload_before_decoding(client, collection_id, settings):
    too_big = "A" * (settings.max_upload_bytes * 4 // 3 + 100)
    r = client.post(f"/v1/collections/{collection_id}/documents",
                    json={"file_name": "a.md", "content_base64": too_big}, headers=OWNER_H)
    assert r.status_code == 413 and r.json()["code"] == "PAYLOAD_TOO_LARGE"


def test_employee_cannot_upload(client, collection_id):
    r = client.post(f"/v1/collections/{collection_id}/documents",
                    json={"file_name": "a.md", "content_base64": b64(b"# a\n\nb")}, headers=EMPLOYEE_H)
    assert r.status_code == 403


def test_get_and_list_documents_include_ingestion_steps(client, collection_id):
    docs = client.get(f"/v1/collections/{collection_id}/documents", headers=EMPLOYEE_H).json()
    assert len(docs) == 6
    detail = client.get(f"/v1/documents/{docs[0]['id']}", headers=EMPLOYEE_H).json()
    assert [s["name"] for s in detail["steps"]][:3] == ["scan", "parse", "normalize"]


def test_get_unknown_document_is_404(client):
    r = client.get("/v1/documents/does-not-exist", headers=EMPLOYEE_H)
    assert r.status_code == 404 and r.json() == {"code": "NOT_FOUND", "message": "Document not found"}


def test_delete_document_tombstones_it(client, collection_id):
    docs = client.get(f"/v1/collections/{collection_id}/documents", headers=OWNER_H).json()
    target = next(d for d in docs if d["file_name"] == "it/vpn-setup.md")
    r = client.delete(f"/v1/documents/{target['id']}", headers=OWNER_H)
    assert r.status_code == 200 and r.json()["status"] == "deleted"


def test_search_returns_hits_with_citations_and_never_above_clearance(client, collection_id):
    r = client.post(f"/v1/collections/{collection_id}/search",
                    json={"query": "salary band grade 5", "top_k": 10}, headers=EMPLOYEE_H)
    assert r.status_code == 200
    body = r.json()
    assert body["retrieval"] == "hybrid-rrf"
    assert all(h["classification"] in ("public", "internal") for h in body["hits"])
    assert all(h["citation"] for h in body["hits"])


def test_search_rejects_empty_query_and_bad_top_k(client, collection_id):
    assert client.post(f"/v1/collections/{collection_id}/search", json={"query": ""}, headers=EMPLOYEE_H).status_code == 422
    assert client.post(f"/v1/collections/{collection_id}/search",
                       json={"query": "x", "top_k": 99}, headers=EMPLOYEE_H).status_code == 422


def test_answers_endpoint_returns_sources(client, collection_id):
    r = client.post(f"/v1/collections/{collection_id}/answers",
                    json={"question": "How many days of annual leave can carry over?"}, headers=EMPLOYEE_H)
    body = r.json()
    assert r.status_code == 200 and body["grounded"] is True and body["sources"]


def test_classification_summary_requires_governance_read(client, collection_id):
    assert client.get(f"/v1/collections/{collection_id}/classification", headers=EMPLOYEE_H).status_code == 403
    r = client.get(f"/v1/collections/{collection_id}/classification", headers=GOV_H)
    assert r.status_code == 200 and "restricted" in r.json()["chunks_by_level"]


def test_recall_endpoint_reports_placeholder_target(client, collection_id):
    r = client.post("/v1/evaluation/recall", json={"collection_id": collection_id, "k": 5}, headers=EMPLOYEE_H)
    body = r.json()
    assert r.status_code == 200
    assert body["target"] is None and body["meets_target"] is None
    assert body["questions_scored"] + body["questions_out_of_scope"] == 6


def test_scan_without_a_configured_source_is_503(client, collection_id):
    r = client.post(f"/v1/collections/{collection_id}/scan", json={"prefix": ""}, headers=OWNER_H)
    assert r.status_code == 503 and r.json()["code"] == "SOURCE_NOT_CONFIGURED"


def test_scan_ingests_a_local_folder(client, collection_id, settings, tmp_path, monkeypatch):
    (tmp_path / "ops").mkdir()
    (tmp_path / "ops" / "shift.md").write_text("# Shift\n\nHand over at 18:00.")
    monkeypatch.setattr(main.tools, "build_source",
                        lambda _settings: LocalFolderSource(str(tmp_path), settings.max_upload_bytes))
    r = client.post(f"/v1/collections/{collection_id}/scan", json={"prefix": "ops/"}, headers=OWNER_H)
    assert r.status_code == 200
    assert r.json()["items"][0]["key"] == "ops/shift.md" and r.json()["items"][0]["status"] == "created"


def test_openapi_documents_every_route_with_summary_and_tags(client):
    spec = client.get("/openapi.json").json()
    assert "/docs" not in spec["paths"]
    operations = [(method, path, op) for path, methods in spec["paths"].items() for method, op in methods.items()]
    assert len(operations) >= 13
    for method, path, op in operations:
        assert op.get("summary"), f"{method} {path} has no summary"
        assert op.get("tags"), f"{method} {path} has no tags"


def test_swagger_ui_is_served(client):
    r = client.get("/docs")
    assert r.status_code == 200 and "swagger" in r.text.lower()

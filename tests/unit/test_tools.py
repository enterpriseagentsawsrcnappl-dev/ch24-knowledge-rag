import pytest

from app import tools
from app.errors import AppError
from app.llm import LocalHashEmbedder
from app.seed import LABELLED_QUESTIONS
from app.store import MemoryStore, terms
from tests.unit.helpers import EMPLOYEE, GOVERNANCE, OWNER, principal

RANK = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}


def _search(seeded, embedder, settings, who, query, **kwargs):
    return tools.search(seeded["store"], embedder, settings, who, seeded["collection_id"], query, **kwargs)


# ---- clearance (acceptance criterion: no returned chunk exceeds the caller's clearance)
@pytest.mark.parametrize("roles, ceiling", [(EMPLOYEE, "internal"), (OWNER, "confidential"), (GOVERNANCE, "confidential")])
def test_ac_no_returned_chunk_exceeds_clearance(seeded, embedder, settings, roles, ceiling):
    who = principal(*roles)
    queries = ["salary band grade 5", "security incident reporting", "annual leave carry over",
               "VPN client install", "public holidays", "expense claims receipts"]
    returned = 0
    for query in queries:
        result = _search(seeded, embedder, settings, who, query, top_k=10)
        for hit in result["hits"]:
            returned += 1
            assert RANK[hit["classification"]] <= RANK[ceiling]
    assert returned > 0


@pytest.mark.parametrize("roles", [("platform_admin",), ("contractor",), ()])
def test_ac_roles_without_knowledge_read_are_denied_by_default(seeded, embedder, settings, roles):
    with pytest.raises(AppError) as exc:
        _search(seeded, embedder, settings, principal(*roles), "annual leave")
    assert exc.value.status == 403


def test_ac_restricted_document_is_invisible_to_employee_even_for_exact_title_terms(seeded, embedder, settings):
    result = _search(seeded, embedder, settings, principal(*EMPLOYEE), "salary bands grade 5 payroll", top_k=10)
    assert all(h["file_name"] != "payroll/salary-bands.md" for h in result["hits"])


def test_ac_governance_cannot_read_restricted_content(seeded, embedder, settings):
    result = _search(seeded, embedder, settings, principal(*GOVERNANCE), "salary band grade", top_k=10)
    assert all(h["classification"] != "restricted" for h in result["hits"])


def test_classification_filter_can_only_narrow_the_scope(seeded, embedder, settings):
    narrowed = _search(seeded, embedder, settings, principal(*EMPLOYEE), "leave", top_k=10, classification="public")
    assert all(h["classification"] == "public" for h in narrowed["hits"])
    widened = _search(seeded, embedder, settings, principal(*EMPLOYEE), "salary band", top_k=10,
                      classification="restricted")
    assert widened["hits"] == []


def test_unknown_role_has_no_permissions_and_is_refused_writes(seeded, store, settings):
    with pytest.raises(AppError) as exc:
        tools.create_collection(store, settings, principal("contractor"), "new")
    assert exc.value.status == 403


def test_employee_cannot_write_and_governance_cannot_retrieve_without_knowledge_read(store, settings, seeded):
    with pytest.raises(AppError) as write_denied:
        tools.create_collection(store, settings, principal(*EMPLOYEE), "new")
    assert write_denied.value.status == 403
    with pytest.raises(AppError) as governance_denied:
        tools.classification_summary(store, principal(*EMPLOYEE), seeded["collection_id"])
    assert governance_denied.value.status == 403


def test_search_checks_collection_exists_and_tenant_scope(seeded, embedder, settings):
    with pytest.raises(AppError) as missing:
        tools.search(seeded["store"], embedder, settings, principal(*EMPLOYEE), "no-such-collection", "leave")
    assert missing.value.status == 404
    with pytest.raises(AppError) as other_tenant:
        tools.search(seeded["store"], embedder, settings, principal(*EMPLOYEE, tenant="tenant-other"),
                     seeded["collection_id"], "leave")
    assert other_tenant.value.status == 404


# ---- fusion and ranking (FR5) -----------------------------------------------
def test_fuse_rrf_sums_reciprocal_ranks_from_both_lists():
    vector = [{"chunk_id": "a", "document_id": "d", "file_name": "f", "chunk_index": 0, "content": "x",
               "classification": "public", "vector_score": 0.9},
              {"chunk_id": "b", "document_id": "d", "file_name": "f", "chunk_index": 1, "content": "y",
               "classification": "public", "vector_score": 0.5}]
    lexical = [{"chunk_id": "b", "document_id": "d", "file_name": "f", "chunk_index": 1, "content": "y",
                "classification": "public", "lexical_score": 0.7}]
    hits = tools.fuse_rrf(vector, lexical, top_k=5, rrf_k=60)
    assert hits[0]["chunk_id"] == "b"  # ranked in both lists beats rank 1 in one list
    assert hits[0]["score"] == pytest.approx(1 / 62 + 1 / 61, abs=1e-5)
    assert hits[0]["vector_score"] == 0.5 and hits[0]["lexical_score"] == 0.7
    assert hits[1]["score"] == pytest.approx(1 / 61, abs=1e-5)


def test_ac_every_hit_carries_a_source_citation(seeded, embedder, settings):
    result = _search(seeded, embedder, settings, principal(*EMPLOYEE), "annual leave", top_k=3)
    assert result["hits"]
    for hit in result["hits"]:
        assert hit["citation"].startswith(hit["file_name"])
        assert hit["document_id"] and hit["chunk_id"]


def test_search_query_is_masked_before_it_is_echoed(seeded, embedder, settings):
    result = _search(seeded, embedder, settings, principal(*EMPLOYEE), "leave for jane@example.com")
    assert "jane@example.com" not in result["query"]


# ---- recall placeholder (acceptance criterion: target is documented and configurable) ----
def test_ac_recall_target_is_configurable_placeholder(seeded, embedder, settings):
    report = tools.evaluate_recall(seeded["store"], embedder, settings, principal(*EMPLOYEE),
                                   seeded["collection_id"], LABELLED_QUESTIONS, k=5)
    assert report["target"] is None
    assert report["meets_target"] is None
    assert "not set" in report["target_status"]
    assert 0.0 <= report["recall_at_k"] <= 1.0


def test_recall_target_when_configured_is_compared_to_measured_value(seeded, embedder, settings):
    configured = settings.model_copy(update={"retrieval_recall_target": 0.0})
    report = tools.evaluate_recall(seeded["store"], embedder, configured, principal(*EMPLOYEE),
                                   seeded["collection_id"], LABELLED_QUESTIONS, k=5)
    assert report["target"] == 0.0 and report["meets_target"] is True
    assert report["target_status"] == "configured"


def test_recall_skips_questions_above_the_callers_clearance(seeded, embedder, settings):
    report = tools.evaluate_recall(seeded["store"], embedder, settings, principal(*EMPLOYEE),
                                   seeded["collection_id"], LABELLED_QUESTIONS, k=5)
    assert report["questions_out_of_scope"] == 2  # confidential and restricted questions
    assert report["questions_scored"] + report["questions_out_of_scope"] == len(LABELLED_QUESTIONS)


def test_recall_is_none_when_nothing_is_in_scope(seeded, embedder, settings):
    report = tools.evaluate_recall(seeded["store"], embedder, settings, principal(*EMPLOYEE),
                                   seeded["collection_id"], [q for q in LABELLED_QUESTIONS if q["expected_classification"] == "restricted"], k=5)
    assert report["questions_scored"] == 0 and report["recall_at_k"] is None and report["meets_target"] is None


# ---- governance summary and tombstones ----------------------------------------
def test_classification_summary_counts_documents_and_chunks_per_level(seeded, settings):
    summary = tools.classification_summary(seeded["store"], principal(*GOVERNANCE), seeded["collection_id"])
    assert set(summary["documents_by_level"]) <= set(RANK)
    assert sum(summary["documents_by_level"].values()) == 6
    assert summary["chunks_by_level"]["restricted"] >= 1


def test_delete_tombstones_document_and_removes_its_chunks(seeded, embedder, settings):
    store = seeded["store"]
    doc = next(d for d in store.list_documents("tenant-demo", seeded["collection_id"]) if d["file_name"] == "it/vpn-setup.md")
    deleted = tools.delete_document(store, principal(*OWNER), doc["id"])
    assert deleted["status"] == "deleted" and deleted["chunk_count"] == 0
    result = _search(seeded, embedder, settings, principal(*EMPLOYEE), "VPN client install")
    assert all(h["document_id"] != doc["id"] for h in result["hits"])


def test_delete_requires_write_permission_and_existing_document(seeded):
    with pytest.raises(AppError) as exc:
        tools.delete_document(seeded["store"], principal(*EMPLOYEE), "missing")
    assert exc.value.status == 403
    with pytest.raises(AppError) as missing:
        tools.delete_document(seeded["store"], principal(*OWNER), "missing")
    assert missing.value.status == 404


def test_memory_store_lexical_scores_use_or_semantics_over_terms():
    store = MemoryStore(16)
    store.create_collection("t", "c", 16)
    cid = store.list_collections("t")[0]["id"]
    doc = store.insert_document({"tenant_id": "t", "collection_id": cid, "file_name": "a.md", "content_type": "text/markdown",
                                 "checksum_sha256": "x", "size_bytes": 1, "status": "ready", "created_by": "u"})
    store.replace_chunks("t", doc["id"], [{"collection_id": cid, "chunk_index": 0, "content": "refund window thirty days",
                                           "section": None, "page": None, "classification": "public",
                                           "embedding": [1.0] + [0.0] * 15}])
    rows = store.lexical_search("t", cid, ["public"], "refund policy", 5)
    assert len(rows) == 1 and rows[0]["lexical_score"] == 0.5
    assert store.lexical_search("t", cid, ["public"], "the of", 5) == []
    assert "refund" in terms("How do I get a refund?")


def test_embedder_is_deterministic_and_normalised():
    embedder = LocalHashEmbedder(64)
    a = embedder.embed_query("annual leave carry over")
    b = embedder.embed_documents(["annual leave carry over"])[0]
    assert a == b
    assert sum(x * x for x in a) == pytest.approx(1.0, abs=1e-9)

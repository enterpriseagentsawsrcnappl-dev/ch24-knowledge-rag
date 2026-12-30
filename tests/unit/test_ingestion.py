import hashlib

import pytest

from app.errors import AppError, SourceError
from app.ingestion import (
    Segment,
    build_source,
    chunk_segments,
    classify,
    ingest_document,
    ingest_source,
    LocalFolderSource,
    luhn_valid,
    mask_sensitive,
    normalize_text,
    parse,
    scan,
)
from app.seed import DEMO_TENANT
from tests.unit.helpers import make_docx, make_pdf

TENANT = "tenant-x"


def _collection(store, settings):
    return store.create_collection(TENANT, "docs", settings.embedding_dimensions)["id"]


# ---- FR1: scan and parse PDF, DOCX and Markdown ------------------------------
def test_scan_accepts_pdf_docx_and_markdown_by_extension_and_magic():
    assert scan("a.pdf", make_pdf("hello"))[0] == "pdf"
    assert scan("a.docx", make_docx([("Normal", "hello")]))[0] == "docx"
    assert scan("a.md", b"# Title\n\nbody")[0] == "markdown"


def test_scan_rejects_unsupported_extension_and_disguised_binary():
    with pytest.raises(AppError) as unsupported:
        scan("tool.exe", b"MZ\x90\x00")
    assert unsupported.value.status == 415
    with pytest.raises(AppError) as disguised:
        scan("report.pdf", b"MZ\x90\x00 not a pdf")
    assert disguised.value.code == "SCAN_BLOCKED"


def test_scan_rejects_empty_file_and_zip_disguised_as_docx():
    with pytest.raises(AppError) as empty:
        scan("a.md", b"")
    assert empty.value.code == "EMPTY_FILE"
    with pytest.raises(AppError) as fake_docx:
        scan("a.docx", b"not a zip file at all")
    assert fake_docx.value.code == "SCAN_BLOCKED"


def test_scan_rejects_binary_markdown():
    with pytest.raises(AppError) as exc:
        scan("notes.md", b"text\x00binary")
    assert exc.value.code == "SCAN_BLOCKED"


def test_parse_pdf_extracts_text_with_page_numbers():
    segments = parse("pdf", make_pdf("Refund window is thirty days."))
    assert segments and segments[0].page == 1
    assert "Refund window" in segments[0].text


def test_parse_docx_keeps_heading_as_section_and_table_rows():
    data = make_docx([("Heading 1", "Leave"), ("Normal", "Annual leave is 25 days."), ("Normal", "Sick leave is 10 days.")])
    segments = parse("docx", data)
    assert segments[0].section == "Leave"
    assert "25 days" in segments[0].text


def test_parse_markdown_splits_sections_and_paragraphs():
    segments = parse("markdown", "# Top\n\nfirst para\nsame para\n\n## Second\n\nsecond para\n".encode())
    assert [s.section for s in segments] == ["Top", "Second"]
    assert segments[0].text == "first para\nsame para"


# ---- FR2: classification stored with each chunk ------------------------------
def test_classify_levels_from_markers_and_pii_types_only():
    assert classify([Segment("plain text")]).level == "public"
    assert classify([Segment("contact a@example.com")]).level == "internal"
    assert classify([Segment("CONFIDENTIAL plan")]).level == "confidential"
    restricted = classify([Segment("RESTRICTED. id 123-45-6789 card 4111 1111 1111 1111")])
    assert restricted.level == "restricted"
    assert "pii:national_id" in restricted.findings and "pii:payment_card" in restricted.findings
    assert all("123-45-6789" not in f for f in restricted.findings)  # finding types only, never values


def test_luhn_check_distinguishes_card_numbers_from_other_digits():
    assert luhn_valid("4111 1111 1111 1111")
    assert not luhn_valid("4111 1111 1111 1112")


def test_mask_sensitive_masks_national_id_card_email_and_phone():
    masked = mask_sensitive("id 123-45-6789, card 4111 1111 1111 1111, mail jane.doe@example.com, call 555-010-0100")
    assert "123-45-6789" not in masked and "***-**-6789" in masked
    assert "4111 1111 1111 1111" not in masked and "**** **** **** 1111" in masked
    assert "jane.doe@example.com" not in masked and "j***@example.com" in masked
    assert "555-010-0100" not in masked and "***-***-0100" in masked


# ---- FR3: chunking with overlap and source references ------------------------
def test_chunk_respects_target_and_keeps_section_and_page_references():
    text = " ".join(f"Sentence number {i} is here." for i in range(200))
    chunks = chunk_segments([Segment(text=text, page=4, section="Policy")], target=300, overlap=60)
    assert len(chunks) > 1
    assert all(len(c.content) <= 300 for c in chunks)
    assert all(c.section == "Policy" and c.page == 4 for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_chunks_never_span_two_segments():
    chunks = chunk_segments([Segment("alpha beta", section="A"), Segment("gamma delta", section="B")])
    assert [(c.content, c.section) for c in chunks] == [("alpha beta", "A"), ("gamma delta", "B")]


def test_chunk_rejects_overlap_not_smaller_than_target():
    with pytest.raises(ValueError):
        chunk_segments([Segment("x")], target=100, overlap=100)


def test_normalize_text_removes_control_characters_and_extra_blank_lines():
    assert normalize_text("a\x07b\r\n\r\n\r\n\r\nc  d") == "a b\n\nc d"


# ---- FR4 and idempotency: pipeline behaviour ---------------------------------
def test_ac_reingest_unchanged_document_creates_no_duplicate_chunks(store, embedder, settings):
    cid = _collection(store, settings)
    data = b"# Policy\n\nRefunds are accepted within 30 days of purchase."
    first, created_first = ingest_document(store, embedder, settings, tenant_id=TENANT, actor_id="u",
                                           collection_id=cid, file_name="policy.md", data=data)
    chunks_before = store.classification_counts(TENANT, cid)
    second, created_second = ingest_document(store, embedder, settings, tenant_id=TENANT, actor_id="u",
                                             collection_id=cid, file_name="policy.md", data=data)
    assert created_first is True and created_second is False
    assert second["id"] == first["id"]
    assert store.classification_counts(TENANT, cid) == chunks_before
    assert len(store.list_documents(TENANT, cid)) == 1


def test_pipeline_records_every_step_and_publishes_ready(store, embedder, settings):
    cid = _collection(store, settings)
    doc, _ = ingest_document(store, embedder, settings, tenant_id=TENANT, actor_id="u", collection_id=cid,
                             file_name="a.md", data=b"# S\n\nSome content here.")
    names = [s["name"] for s in doc["steps"]]
    assert names == ["scan", "parse", "normalize", "classify", "chunk", "embed", "index", "publish"]
    assert doc["status"] == "ready" and doc["classification"] == "public" and doc["chunk_count"] == 1


def test_ac_failures_are_reported_not_treated_as_success(store, embedder, settings):
    cid = _collection(store, settings)
    with pytest.raises(AppError) as exc:
        ingest_document(store, embedder, settings, tenant_id=TENANT, actor_id="u", collection_id=cid,
                        file_name="blank.md", data=b"   \n\n  ")
    assert exc.value.code == "INGESTION_FAILED"
    stored = store.list_documents(TENANT, cid)
    assert len(stored) == 1 and stored[0]["status"] == "failed"


def test_pipeline_failure_during_embedding_marks_document_failed(store, settings):
    class BrokenEmbedder:
        model_name = "broken"
        dimensions = settings.embedding_dimensions

        def embed_documents(self, texts):
            raise RuntimeError("model down")

        def embed_query(self, text):
            raise RuntimeError("model down")

    cid = _collection(store, settings)
    with pytest.raises(AppError) as exc:
        ingest_document(store, BrokenEmbedder(), settings, tenant_id=TENANT, actor_id="u", collection_id=cid,
                        file_name="a.md", data=b"# S\n\nText.")
    assert exc.value.code == "INGESTION_FAILED"
    doc = store.list_documents(TENANT, cid)[0]
    assert doc["status"] == "failed" and doc["error"] == "RuntimeError"
    assert [s for s in doc["steps"] if s["status"] == "failed"][0]["name"] == "embed"


def test_ingest_rejects_unknown_collection_oversize_and_dimension_mismatch(store, embedder, settings):
    cid = _collection(store, settings)
    with pytest.raises(AppError) as missing:
        ingest_document(store, embedder, settings, tenant_id=TENANT, actor_id="u", collection_id="nope",
                        file_name="a.md", data=b"x")
    assert missing.value.status == 404
    small = settings.model_copy(update={"max_upload_bytes": 4})
    with pytest.raises(AppError) as big:
        ingest_document(store, embedder, small, tenant_id=TENANT, actor_id="u", collection_id=cid,
                        file_name="a.md", data=b"0123456789")
    assert big.value.status == 413
    other = store.create_collection(TENANT, "other-dims", 128)["id"]
    with pytest.raises(AppError) as mismatch:
        ingest_document(store, embedder, settings, tenant_id=TENANT, actor_id="u", collection_id=other,
                        file_name="a.md", data=b"# S\n\nx")
    assert mismatch.value.code == "DIMENSION_MISMATCH"


def test_stored_chunks_are_masked_but_classified_on_raw_text(store, embedder, settings):
    cid = _collection(store, settings)
    doc, _ = ingest_document(store, embedder, settings, tenant_id=TENANT, actor_id="u", collection_id=cid,
                             file_name="p.md", data=b"# Pay\n\nEmployee id 123-45-6789 on file.")
    assert doc["classification"] == "restricted"
    stored = [c for c in store._chunks.values() if c["document_id"] == doc["id"]]
    assert "123-45-6789" not in stored[0]["content"]


def test_checksum_is_the_idempotency_key(store, embedder, settings):
    cid = _collection(store, settings)
    data = b"# S\n\nSame bytes."
    doc, _ = ingest_document(store, embedder, settings, tenant_id=TENANT, actor_id="u", collection_id=cid,
                             file_name="a.md", data=data)
    assert doc["checksum_sha256"] == hashlib.sha256(data).hexdigest()




# ---- sources ------------------------------------------------------------------
def test_local_source_lists_supported_files_under_prefix(tmp_path):
    (tmp_path / "hr").mkdir()
    (tmp_path / "hr" / "leave.md").write_text("# L\n\ntext")
    (tmp_path / "notes.exe").write_bytes(b"x")
    source = LocalFolderSource(str(tmp_path), max_bytes=1000)
    assert source.list_keys("") == ["hr/leave.md"]
    assert source.list_keys("other") == []
    assert source.uri("hr/leave.md") == "local://hr/leave.md"


def test_local_source_refuses_keys_outside_the_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "secret.md").write_text("outside")
    source = LocalFolderSource(str(root), max_bytes=1000)
    with pytest.raises(SourceError):
        source.read("../secret.md")


def test_local_source_reports_missing_folder_and_oversize_object(tmp_path):
    with pytest.raises(SourceError):
        LocalFolderSource(str(tmp_path / "absent"), max_bytes=10).list_keys("")
    (tmp_path / "big.md").write_text("x" * 50)
    with pytest.raises(SourceError):
        LocalFolderSource(str(tmp_path), max_bytes=10).read("big.md")


def test_ingest_source_reports_each_outcome_and_continues_after_a_failure(tmp_path, store, embedder, settings):
    (tmp_path / "good.md").write_text("# G\n\nGood content.")
    (tmp_path / "blank.md").write_text("   ")
    source = LocalFolderSource(str(tmp_path), max_bytes=10_000)
    cid = _collection(store, settings)
    results = ingest_source(store, embedder, settings, source, tenant_id=TENANT, actor_id="u",
                            collection_id=cid, prefix="")
    by_key = {r["key"]: r for r in results}
    assert by_key["good.md"]["status"] == "created"
    assert by_key["blank.md"]["status"] == "failed" and by_key["blank.md"]["error"]
    again = ingest_source(store, embedder, settings, source, tenant_id=TENANT, actor_id="u",
                          collection_id=cid, prefix="")
    assert {r["key"]: r["status"] for r in again}["good.md"] == "duplicate"


def test_build_source_is_none_when_not_configured(settings, tmp_path):
    assert build_source(settings) is None
    assert isinstance(build_source(settings.model_copy(update={"local_source_root": str(tmp_path)})), LocalFolderSource)


def test_seeded_demo_collection_is_idempotent(seeded, store, embedder, settings):
    from app.seed import seed_demo

    before = store.classification_counts(DEMO_TENANT, seeded["collection_id"])
    results = seed_demo(store, embedder, settings)
    assert all(r["created"] is False for r in results)
    assert store.classification_counts(DEMO_TENANT, seeded["collection_id"]) == before


def test_failed_document_is_retried_when_the_same_bytes_arrive_again(store, settings):
    class FlakyEmbedder:
        model_name = "flaky"
        dimensions = settings.embedding_dimensions

        def embed_documents(self, texts):
            raise RuntimeError("model down")

        def embed_query(self, text):
            raise RuntimeError("model down")

    from app.llm import LocalHashEmbedder

    cid = _collection(store, settings)
    data = b"# Retry\n\nSame bytes after the model recovers."
    with pytest.raises(AppError):
        ingest_document(store, FlakyEmbedder(), settings, tenant_id=TENANT, actor_id="u", collection_id=cid,
                        file_name="r.md", data=data)
    doc, created = ingest_document(store, LocalHashEmbedder(settings.embedding_dimensions), settings,
                                   tenant_id=TENANT, actor_id="u", collection_id=cid, file_name="r.md", data=data)
    assert created is True and doc["status"] == "ready"
    statuses = sorted(d["status"] for d in store.list_documents(TENANT, cid))
    assert statuses == ["failed", "ready"]


def test_upload_while_identical_document_is_processing_returns_409(store, embedder, settings):
    cid = _collection(store, settings)
    data = b"# Busy\n\nAlready processing."
    checksum = hashlib.sha256(data).hexdigest()
    store.insert_document({"tenant_id": TENANT, "collection_id": cid, "file_name": "b.md",
                           "content_type": "text/markdown", "checksum_sha256": checksum, "size_bytes": len(data),
                           "status": "processing", "created_by": "other"})
    with pytest.raises(AppError) as exc:
        ingest_document(store, embedder, settings, tenant_id=TENANT, actor_id="u", collection_id=cid,
                        file_name="b.md", data=data)
    assert exc.value.status == 409 and exc.value.code == "IN_PROGRESS"

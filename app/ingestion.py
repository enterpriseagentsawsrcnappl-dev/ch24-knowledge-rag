"""Ingestion pipeline (a library, not an agent): sources, scan, parse, normalise, classify, chunk, embed, index, publish.

Each step is recorded in document.steps so operators can see where a failure happened. Any error
marks the document failed; a failed run is never reported as success.

Idempotency: a document is identified by (tenant, collection, sha256). Uploading the same bytes
again returns the live document with created=False and writes nothing. Re-processing replaces that
document's chunks in one transaction, so an interrupted run can be retried.

Classification runs on the raw text, before masking. Chunks are stored masked (card, national id,
email and phone patterns), and only the finding types are recorded, never the matched values.
"""

from __future__ import annotations

import hashlib
import io
import logging
import re
import time
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol, TypeVar

from app.config import Settings
from app.errors import AppError, SourceError
from app.llm import Embedder
from app.store import Store

log = logging.getLogger(__name__)
T = TypeVar("T")

STEP_NAMES = ("scan", "parse", "normalize", "classify", "chunk", "embed", "index", "publish")
SUPPORTED_EXTENSIONS: dict[str, tuple[str, str]] = {
    ".pdf": ("pdf", "application/pdf"),
    ".docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ".md": ("markdown", "text/markdown"),
    ".markdown": ("markdown", "text/markdown"),
}
_BLOCKED_MAGIC = (b"MZ", b"\x7fELF", b"\xca\xfe\xba\xbe", b"#!")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
_PHONE = re.compile(r"(?<!\d)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)")
_MARKERS = (
    ("restricted", re.compile(r"\bRESTRICTED\b")),
    ("confidential", re.compile(r"\bCONFIDENTIAL\b")),
    ("internal", re.compile(r"\bINTERNAL\s+ONLY\b", re.IGNORECASE)),
)
RANK = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}
LEVELS = tuple(RANK)


@dataclass(frozen=True)
class Segment:
    text: str
    page: int | None = None
    section: str | None = None


@dataclass(frozen=True)
class Classification:
    level: str
    findings: tuple[str, ...]  # finding TYPES only


@dataclass(frozen=True)
class Chunk:
    chunk_index: int
    content: str
    section: str | None
    page: int | None


# ---- scan and parse ---------------------------------------------------------
def scan(file_name: str, data: bytes) -> tuple[str, str]:
    """Return (kind, detail). Type comes from the extension AND the leading bytes."""
    ext = Path(file_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise AppError(415, "UNSUPPORTED_MEDIA_TYPE", f"File type for '{file_name}' is not supported",
                       {"supported": sorted(SUPPORTED_EXTENSIONS)})
    if not data:
        raise AppError(422, "EMPTY_FILE", "The uploaded file is empty")
    kind, mime = SUPPORTED_EXTENSIONS[ext]
    if kind == "markdown":
        if b"\x00" in data:
            raise AppError(422, "SCAN_BLOCKED", "Binary content found in a text document")
    else:
        if any(data.startswith(m) for m in _BLOCKED_MAGIC):
            raise AppError(422, "SCAN_BLOCKED", "Content signature does not match an allowed document type")
    if kind == "pdf" and not data.startswith(b"%PDF"):
        raise AppError(422, "SCAN_BLOCKED", "PDF signature missing; file rejected")
    if kind == "docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise AppError(422, "SCAN_BLOCKED", "DOCX package is missing word/document.xml")
        except zipfile.BadZipFile as exc:
            raise AppError(422, "SCAN_BLOCKED", "DOCX container is not a valid zip package") from exc
    return kind, f"type={mime} bytes={len(data)} magic=ok; signature check only (no malware engine configured)"


def parse(kind: str, data: bytes) -> list[Segment]:
    if kind == "pdf":
        return _parse_pdf(data)
    if kind == "docx":
        return _parse_docx(data)
    return _parse_markdown(data.decode("utf-8", errors="replace"))


def _parse_pdf(data: bytes) -> list[Segment]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    out: list[Segment] = []
    for number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            out.append(Segment(text=text, page=number))
    return out


def _parse_docx(data: bytes) -> list[Segment]:
    from docx import Document
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(io.BytesIO(data))
    section: str | None = None
    out: list[Segment] = []
    # Walk the body in document order so a table belongs to the heading above it.
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            para = Paragraph(child, doc)
            text = para.text.strip()
            if not text:
                continue
            style = para.style.name if para.style is not None else ""
            if style.lower().startswith("heading") or style == "Title":
                section = text
                continue
            out.append(Segment(text=text, section=section))
        elif child.tag == qn("w:tbl"):
            rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in Table(child, doc).rows]
            if rows:
                out.append(Segment(text="\n".join(rows), section=section))
    return out


def _parse_markdown(text: str) -> list[Segment]:
    section: str | None = None
    out: list[Segment] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            out.append(Segment(text="\n".join(buffer).strip(), section=section))
            buffer.clear()

    for line in text.splitlines():
        heading = re.match(r"^#{1,6}\s+(.*)$", line)
        if heading:
            flush()
            section = heading.group(1).strip()
            continue
        if not line.strip():
            flush()
            continue
        buffer.append(line)
    flush()
    return [s for s in out if s.text]


# ---- normalise, classify, mask ----------------------------------------------
def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub(" ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_segments(segments: list[Segment]) -> list[Segment]:
    out = []
    for seg in segments:
        cleaned = normalize_text(seg.text)
        if cleaned:
            out.append(Segment(text=cleaned, page=seg.page, section=seg.section))
    return out


def luhn_valid(number: str) -> bool:
    digits = [int(c) for c in re.sub(r"\D", "", number)]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def classify(segments: list[Segment]) -> Classification:
    """Rule-based sensitivity classification. Returns the highest level found.

    Explicit markers set their level. A national-id pattern or a Luhn-valid card number is
    restricted. An email address or phone number is internal. No finding means public.
    """
    text = "\n".join(s.text for s in segments)
    level = "internal"
    findings: list[str] = []
    for name, pattern in _MARKERS:
        if pattern.search(text):
            findings.append(f"marker:{name}")
            if RANK[name] > RANK[level]:
                level = name
    if _SSN.search(text):
        findings.append("pii:national_id")
        level = "restricted"
    if any(luhn_valid(m.group(0)) for m in _CARD.finditer(text)):
        findings.append("pii:payment_card")
        level = "restricted"
    if _EMAIL.search(text):
        findings.append("pii:email")
    if _PHONE.search(text):
        findings.append("pii:phone")
    if not findings:
        level = "public"
    return Classification(level=level, findings=tuple(sorted(set(findings))))


def mask_sensitive(text: str) -> str:
    """Mask national ids, card-like numbers, emails and phone numbers before storage or any reply."""
    text = _SSN.sub(lambda m: "***-**-" + m.group(0)[-4:], text)
    text = _CARD.sub(lambda m: "**** **** **** " + re.sub(r"\D", "", m.group(0))[-4:], text)
    text = _EMAIL.sub(lambda m: m.group(0)[0] + "***@" + m.group(0).split("@", 1)[1], text)
    text = _PHONE.sub(lambda m: "***-***-" + re.sub(r"\D", "", m.group(0))[-4:], text)
    return text


# ---- chunk ------------------------------------------------------------------
def chunk_segments(segments: list[Segment], target: int = 800, overlap: int = 120) -> list[Chunk]:
    """Paragraph-aware chunking with overlap. A chunk never spans two segments (page or section)."""
    if target <= overlap:
        raise ValueError("target must be greater than overlap")
    chunks: list[Chunk] = []
    for seg in segments:
        buffer = ""
        for para in [p.strip() for p in seg.text.split("\n\n") if p.strip()]:
            for piece in _split_long(para, target):
                if buffer and len(buffer) + 2 + len(piece) > target:
                    chunks.append(Chunk(len(chunks), buffer, seg.section, seg.page))
                    carry = buffer[-overlap:].split(" ", 1)[-1]
                    # The overlap is kept only when carry plus piece still fits the target size.
                    buffer = f"{carry}\n\n{piece}" if carry and len(carry) + 2 + len(piece) <= target else piece
                else:
                    buffer = f"{buffer}\n\n{piece}".strip() if buffer else piece
        if buffer:
            chunks.append(Chunk(len(chunks), buffer, seg.section, seg.page))
    return chunks


def _split_long(text: str, target: int) -> list[str]:
    if len(text) <= target:
        return [text]
    pieces: list[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        while len(sentence) > target:
            head, sentence = sentence[:target], sentence[target:]
            if current:
                pieces.append(current)
                current = ""
            pieces.append(head)
        if current and len(current) + 1 + len(sentence) > target:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


# ---- pipeline ---------------------------------------------------------------
def _timed(steps: list[dict[str, Any]], name: str, fn: Callable[[], T]) -> T:
    started = time.perf_counter()
    steps.append({"name": name, "status": "done", "detail": "", "duration_ms": 0.0})
    result = fn()
    steps[-1]["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
    return result


def _mark_failed(store: Store, tenant_id: str, doc_id: str, steps: list[dict[str, Any]], message: str) -> None:
    if steps and steps[-1]["status"] == "done":
        steps[-1]["status"] = "failed"
        steps[-1]["detail"] = message
    store.update_document(tenant_id, doc_id, {"status": "failed", "error": message, "steps": steps})


def ingest_document(
    store: Store,
    embedder: Embedder,
    settings: Settings,
    *,
    tenant_id: str,
    actor_id: str,
    collection_id: str,
    file_name: str,
    data: bytes,
    source_uri: str | None = None,
) -> tuple[dict[str, Any], bool]:
    """Run the full pipeline. Returns (document, created); created=False is an idempotent replay."""
    collection = store.get_collection(tenant_id, collection_id)
    if collection is None:
        raise AppError(404, "NOT_FOUND", "Collection not found")
    if collection["embedding_dimensions"] != embedder.dimensions:
        raise AppError(422, "DIMENSION_MISMATCH", "Collection dimensions do not match the embedding model")
    if len(data) > settings.max_upload_bytes:
        raise AppError(413, "PAYLOAD_TOO_LARGE", "File exceeds the upload limit", {"max_bytes": settings.max_upload_bytes})

    checksum = hashlib.sha256(data).hexdigest()
    existing = store.find_live_document(tenant_id, collection_id, checksum)
    if existing is not None:
        if existing["status"] == "processing":
            raise AppError(409, "IN_PROGRESS", "An identical document is still being processed; retry shortly")
        return existing, False

    steps: list[dict[str, Any]] = []
    kind, scan_detail = _timed(steps, "scan", lambda: scan(file_name, data))
    steps[-1]["detail"] = scan_detail
    doc = store.insert_document({
        "tenant_id": tenant_id, "collection_id": collection_id, "file_name": file_name,
        "content_type": SUPPORTED_EXTENSIONS[Path(file_name).suffix.lower()][1], "checksum_sha256": checksum,
        "size_bytes": len(data), "status": "processing", "source_uri": source_uri, "created_by": actor_id,
    })
    if doc is None:  # a concurrent identical upload won the race
        raced = store.find_live_document(tenant_id, collection_id, checksum)
        if raced is None:
            raise AppError(409, "CONFLICT", "Concurrent upload conflict; retry")
        return raced, False
    doc_id = doc["id"]

    try:
        segments = _timed(steps, "parse", lambda: parse(kind, data))
        if not segments:
            raise AppError(422, "INGESTION_FAILED", "No extractable text was found in the document")
        segments = _timed(steps, "normalize", lambda: normalize_segments(segments))
        verdict = _timed(steps, "classify", lambda: classify(segments))
        steps[-1]["detail"] = f"level={verdict.level}; findings={list(verdict.findings) or 'none'}"
        chunks = _timed(steps, "chunk", lambda: chunk_segments(segments, settings.chunk_target, settings.chunk_overlap))
        steps[-1]["detail"] = f"{len(chunks)} chunks"
        masked = [mask_sensitive(c.content) for c in chunks]
        vectors = _timed(steps, "embed", lambda: embedder.embed_documents(masked))
        steps[-1]["detail"] = f"{len(vectors)} vectors, model={embedder.model_name}"
        rows = [
            {"collection_id": collection_id, "chunk_index": c.chunk_index, "content": text, "section": c.section,
             "page": c.page, "classification": verdict.level, "embedding": vec}
            for c, text, vec in zip(chunks, masked, vectors)
        ]
        _timed(steps, "index", lambda: store.replace_chunks(tenant_id, doc_id, rows))
        steps[-1]["detail"] = f"{len(rows)} chunks stored with classification={verdict.level}"
        _timed(steps, "publish", lambda: None)
        steps[-1]["detail"] = "document status=ready"
        row = store.update_document(tenant_id, doc_id, {
            "status": "ready", "classification": verdict.level, "chunk_count": len(rows), "steps": steps,
        })
        return row or doc, True
    except AppError as exc:
        _mark_failed(store, tenant_id, doc_id, steps, exc.message)
        raise
    except Exception as exc:  # noqa: BLE001 - recorded, then surfaced as a generic error
        log.exception("ingestion failed for document %s", doc_id)
        _mark_failed(store, tenant_id, doc_id, steps, type(exc).__name__)
        raise AppError(422, "INGESTION_FAILED", "Document processing failed; see document steps") from exc


# ---- sources ----------------------------------------------------------------
class ObjectSource(Protocol):
    def list_keys(self, prefix: str) -> list[str]: ...
    def read(self, key: str) -> bytes: ...
    def uri(self, key: str) -> str: ...


class LocalFolderSource:
    """Scans a local folder. Used offline; keys can never resolve outside the root."""

    def __init__(self, root: str, max_bytes: int) -> None:
        self.root = Path(root).resolve()
        self.max_bytes = max_bytes

    def list_keys(self, prefix: str) -> list[str]:
        if not self.root.is_dir():
            raise SourceError("source folder does not exist")
        keys = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*")
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS]
        return sorted(k for k in keys if k.startswith(prefix))

    def read(self, key: str) -> bytes:
        target = (self.root / key).resolve()
        if not target.is_relative_to(self.root) or not target.is_file():
            raise SourceError("object not found or outside the source root")
        if target.stat().st_size > self.max_bytes:
            raise SourceError("object exceeds the upload limit")
        return target.read_bytes()

    def uri(self, key: str) -> str:
        return f"local://{key}"


class S3Source:
    """Scans an S3 bucket. Bounded timeouts and retries; not exercised by the offline unit tests."""

    def __init__(self, bucket: str, settings: Settings) -> None:
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self.max_bytes = settings.max_upload_bytes
        self._client = boto3.client(
            "s3", region_name=settings.aws_region,
            config=Config(connect_timeout=settings.aws_timeout_seconds, read_timeout=settings.aws_timeout_seconds,
                          retries={"max_attempts": settings.aws_max_attempts, "mode": "standard"}),
        )

    def list_keys(self, prefix: str) -> list[str]:
        from botocore.exceptions import BotoCoreError, ClientError

        keys: list[str] = []
        try:
            for page in self._client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix):
                for obj in page.get("Contents", []):
                    if Path(obj["Key"]).suffix.lower() in SUPPORTED_EXTENSIONS:
                        keys.append(obj["Key"])
        except (BotoCoreError, ClientError) as exc:
            raise SourceError("S3 listing failed") from exc
        return sorted(keys)

    def read(self, key: str) -> bytes:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            obj = self._client.get_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            raise SourceError("S3 read failed") from exc
        if obj["ContentLength"] > self.max_bytes:
            raise SourceError("object exceeds the upload limit")
        return obj["Body"].read()

    def uri(self, key: str) -> str:
        return f"s3://{self.bucket}/{key}"


def build_source(settings: Settings) -> ObjectSource | None:
    if settings.s3_bucket:
        return S3Source(settings.s3_bucket, settings)
    if settings.local_source_root:
        return LocalFolderSource(settings.local_source_root, settings.max_upload_bytes)
    return None


def ingest_source(store: Store, embedder: Embedder, settings: Settings, source: ObjectSource, *,
                  tenant_id: str, actor_id: str, collection_id: str, prefix: str) -> list[dict[str, Any]]:
    """Ingest every supported object under a prefix. One failure is reported and does not stop the run."""
    try:
        keys = source.list_keys(prefix)
    except SourceError as exc:
        raise AppError(502, "SOURCE_UNAVAILABLE", str(exc)) from exc
    results: list[dict[str, Any]] = []
    for key in keys:
        try:
            data = source.read(key)
            doc, created = ingest_document(
                store, embedder, settings, tenant_id=tenant_id, actor_id=actor_id, collection_id=collection_id,
                file_name=key, data=data, source_uri=source.uri(key),
            )
            results.append({"key": key, "status": "created" if created else "duplicate",
                            "document_id": doc["id"], "error": None})
        except (AppError, SourceError) as exc:
            message = exc.message if isinstance(exc, AppError) else str(exc)
            results.append({"key": key, "status": "failed", "document_id": None, "error": message})
    return results

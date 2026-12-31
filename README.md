# ch24: Enterprise Knowledge Ingestion and Hybrid Retrieval

A shared knowledge platform for enterprise documents. It ingests PDF, DOCX and Markdown files (scan, parse, normalise,
classify, chunk, embed), stores each chunk with its sensitivity label and source reference, and answers questions with
hybrid retrieval: pgvector cosine search plus full-text search, merged with reciprocal rank fusion. Clearance is applied
in the store query, before ranking, so a chunk above the caller's clearance is never a candidate. Card-like numbers,
national-id patterns, emails and phone numbers are masked before storage and before any reply.

PRD: [PRD-CH24-KNOWLEDGE-RAG](../../../PRDs/PRD-CH24-KNOWLEDGE-RAG.md)

All data is synthetic. Passwords in `docker-compose.yml` are local-only demo values.

## Architecture and flow diagrams

Full diagrams, each with a short description, are in `docs/`: [architecture](docs/architecture.md),
[request flow](docs/request-flow.md), [agentic flow](docs/agentic-flow.md),
[MCP and agent invocations](docs/mcp-agent-invocations.md).

```mermaid
flowchart LR
  REST["FastAPI app/main.py"] --> Tools["app/tools.py RBAC, search, recall"]
  MCP["MCP server app/mcp_server.py"] --> Tools
  Tools --> Pipeline["app/ingestion.py scan parse classify chunk"]
  Tools --> Store["app/store.py PostgreSQL with pgvector"]
  Pipeline --> Store
```

```mermaid
sequenceDiagram
  participant O as Knowledge owner
  participant API as app/main.py
  participant P as app/ingestion.py
  participant S as Store
  O->>API: POST /v1/collections/{id}/documents
  API->>P: ingest_document (checksum, scan, parse, classify, chunk, embed)
  P->>S: replace_chunks in one transaction, status ready
  API-->>O: 201 created, or 200 for an identical replay
```

```mermaid
stateDiagram-v2
  [*] --> Scanning
  Scanning --> Processing : type and signature ok
  Processing --> Ready : all steps done
  Processing --> Failed : any step fails
  Ready --> Deleted : tombstone
```

## What is in the folder

| Path | Purpose |
|---|---|
| `app/config.py` | Settings (env prefix `KNOWLEDGE_`), including the recall target placeholder |
| `app/store.py` | `Store` protocol; `MemoryStore` (tests) and `PostgresStore` (pgvector, HNSW, GIN) |
| `app/llm.py` | Embedders: `LocalHashEmbedder` (offline, default) and `BedrockEmbedder` (Titan V2, AWS) |
| `app/ingestion.py` | Pipeline (scan, parse, normalise, classify, chunk, mask, embed, index, publish) and the S3 and local-folder source adapters |
| `app/tools.py` | Tool layer: permissions, clearance, `search` with RRF, governance summary, recall |
| `app/agent.py` | `KnowledgeAgent`: one question, one retrieval, one grounded answer with sources |
| `app/mcp_server.py` | MCP server (FastMCP) with the same tools |
| `app/seed.py` | Synthetic demo policies (one per level) and the labelled question set |
| `app/main.py` | FastAPI app; every route has tags, a summary and typed models |
| `tests/unit/` | 88 offline tests |
| `ui/` | React UI (Vite, TypeScript, vitest): Overview, API reference, Knowledge Base, Check My Understanding |
| `docker-compose.yml` | Stack: `postgres` (pgvector), `api` (19024) and `ui` (18024) |

## How to run

Unit tests (no network, no AWS, no Docker):

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"
python -m pytest -q -p no:cacheprovider tests/unit --cov=app --cov-report=term
```

The full stack with docker compose (UI on port 18024, API on 19024, pgvector Postgres on 25024):

```bash
docker compose up --build
curl http://localhost:19024/health/ready
open http://localhost:18024      # the UI
open http://localhost:19024/docs # Swagger UI
```

The `api` service must be healthy before the `ui` service starts. `docker compose down` stops both.

Identity comes from gateway headers, not the body: `X-Tenant-Id`, `X-Principal-Id` and `X-Roles` (comma-separated).
Missing `X-Tenant-Id` or `X-Principal-Id` returns 401. Try the demo roles `employee`, `knowledge_owner` and
`data_governance`:

```bash
H='-H X-Tenant-Id:tenant-demo -H X-Principal-Id:emp-1 -H X-Roles:employee'
curl $H http://localhost:19024/v1/collections
```

## UI

The UI is a Vite and React 18 app in `ui/`, built on the same shell as the course's ch30 project. It is served on
**port 18024**. Its dev and preview servers proxy `/v1`, `/health`, `/openapi.json` and `/docs` to the API (port 19024 locally,
`http://api:8000` inside compose).

Left menu, in order:

- **Overview**: the ingestion and retrieval flows as animated SVG diagrams, status cards from `/health/ready` and
  `/v1/collections`, and a question box that calls `search` and `answers`.
- **API reference**: every operation in `/openapi.json` with its method, path, summary, tags, request and response models,
  and a link to Swagger UI at `/docs`.
- **Knowledge Base**: **Term glossary**, **About this Project** and **Tools & Frameworks**. The **Code explainer** is a tab
  in the same section.
- **Check My Understanding** (bottom of the menu): ten multiple-choice questions, four options each, one correct answer, with
  an explanation.

The role picker in the top bar changes the `X-Roles` header the UI sends (`employee`, `knowledge_owner` or
`data_governance`). The UI sends the tenant and principal as fixed demo values.

Run the UI on its own against a running API (from `ui/`):

```bash
npm ci
npm run dev        # http://localhost:18024, proxies to localhost:19024
npm test           # vitest, offline: no backend needed
npm run build      # typecheck and production build
```

## Endpoints

| Method | Path | Permission | Purpose |
|---|---|---|---|
| GET | `/health/live` | none | Liveness |
| GET | `/health/ready` | none | Build: embedding provider, model, dimensions, store, recall target |
| POST | `/v1/collections` | `knowledge:write` | Create a collection (201, 409 on a duplicate name) |
| GET | `/v1/collections` | `knowledge:read` | Collections with document and chunk counts |
| GET | `/v1/collections/{id}/documents` | `knowledge:read` | Documents in a collection |
| POST | `/v1/collections/{id}/documents` | `knowledge:write` | Upload one file as base64 JSON (201 new, 200 replay, 409 while an identical upload is still processing) |
| POST | `/v1/collections/{id}/scan` | `knowledge:write` | Ingest every supported object under a prefix from the configured source (503 if none) |
| GET | `/v1/documents/{id}` | `knowledge:read` | One document with its ingestion steps |
| DELETE | `/v1/documents/{id}` | `knowledge:write` | Tombstone: chunks removed, document kept as deleted |
| POST | `/v1/collections/{id}/search` | `knowledge:read` | Hybrid search with citations |
| POST | `/v1/collections/{id}/answers` | `knowledge:read` | Grounded answer with sources, or a no-source answer |
| GET | `/v1/collections/{id}/classification` | `governance:read` | Counts of documents and chunks per level |
| POST | `/v1/evaluation/recall` | `knowledge:read` | Recall@k on the labelled set, scored for the caller |

Swagger UI is at `/docs`, the OpenAPI document at `/openapi.json`. Errors use `{"code", "message"}`; a 403 means the
role lacks the permission, and a role with no clearance-carrying role gets no chunks.

## MCP tools

Run over stdio with `python -m app.mcp_server`. The host passes `tenant_id`, `principal_id` and `roles` in each call.

- `knowledge.collections(tenant_id, principal_id, roles)`
- `knowledge.search(tenant_id, principal_id, roles, collection_id, query, top_k)`
- `knowledge.answer(tenant_id, principal_id, roles, collection_id, question)`
- `knowledge.upload(tenant_id, principal_id, roles, collection_id, file_name, content_base64)`: the only write, explicit

## Access model

| Role | Permissions | Highest classification it can retrieve |
|---|---|---|
| `employee` | `knowledge:read` | internal |
| `knowledge_owner` | `knowledge:read`, `knowledge:write` | confidential |
| `data_governance` | `knowledge:read`, `governance:read` | confidential |
| any other role | none | none (403 on every knowledge route) |

Levels are ordered public < internal < confidential < restricted. In this demo nothing is cleared to `restricted`, so the
payroll document is invisible to every role. That is deliberate and tested.

## Classification and masking

- Explicit markers set the level: `RESTRICTED`, `CONFIDENTIAL`, `INTERNAL ONLY`.
- A national-id pattern or a Luhn-valid card number sets `restricted`. An email or phone number sets `internal`. No finding
  means `public`.
- Classification runs on the raw text. Stored chunks and replies are masked. The stored finding list holds finding types
  only (for example `pii:email`), never the matched values.

## Retrieval

Each retriever returns `top_k * candidate_multiplier` candidates, filtered by tenant, collection, `ready` status and allowed
levels. Reciprocal rank fusion then scores each chunk as the sum of `1 / (rrf_k + rank)` over the lists that returned it
(`rrf_k` = 60). The vector list uses pgvector cosine distance (HNSW). The lexical list uses `to_tsquery` with OR over the
query terms, scored by `ts_rank_cd` in PostgreSQL and by term coverage in the in-memory store. The two stores rank
lexically differently, so their numbers are not comparable.

The answer agent takes the sentences with the most query-term overlap from the cleared hits. It answers only when a
sentence shares at least two query terms (or all of them for a one-term question). Otherwise it returns the no-source
answer and no sources.

## Recall target: placeholder

PRD section 8 requires recall on a labelled question set to meet a target agreed with the knowledge owner, to be set before
build. **The target is not set.** It is a documented, configurable placeholder:

- `KNOWLEDGE_RETRIEVAL_RECALL_TARGET` is unset by default (`retrieval_recall_target = None`).
- `POST /v1/evaluation/recall` reports the measured recall@k for the caller, `target: null`, `meets_target: null`, and the
  status `not set: agree the target with the knowledge owner before build`.
- When a value is set (a fraction between 0 and 1), `meets_target` compares the measured recall with it.

The labelled set in `app/seed.py` has six synthetic questions, each with one expected document. It exists to exercise the
mechanism. It is not the agreed evaluation set.

## Configuration

Environment variables, prefix `KNOWLEDGE_`: `DATABASE_URL` (unset means in-memory), `EMBEDDING_PROVIDER` (`local` or `bedrock`),
`EMBEDDING_DIMENSIONS` (256), `BEDROCK_EMBEDDING_MODEL_ID` (`amazon.titan-embed-text-v2:0`), `AWS_REGION`, `MAX_UPLOAD_BYTES`,
`CHUNK_TARGET` (800), `CHUNK_OVERLAP` (120), `RRF_K` (60), `LOCAL_SOURCE_ROOT`, `S3_BUCKET`, `AWS_TIMEOUT_SECONDS` (10),
`AWS_MAX_ATTEMPTS` (3), `RETRIEVAL_RECALL_TARGET` (unset), `RECALL_K` (5).

## Tests and coverage

Measured in this pass with `python -m pytest -q -p no:cacheprovider tests/unit --cov=app --cov-report=term`:
**88 passed, 0 failed**, line coverage **88%** of `app/` (1087 statements, 133 missed). The missed lines are mostly the
PostgresStore SQL and the AWS adapter branches (`S3Source`, `BedrockEmbedder`), which no offline test runs.

Acceptance criteria covered by named offline tests:

| PRD criterion | Test |
|---|---|
| No returned chunk exceeds the caller's clearance | `test_ac_no_returned_chunk_exceeds_clearance`, `test_ac_restricted_document_is_invisible_to_employee_even_for_exact_title_terms`, `test_ac_governance_cannot_read_restricted_content` |
| Re-ingesting an unchanged document creates no duplicate chunks | `test_ac_reingest_unchanged_document_creates_no_duplicate_chunks` (and `test_upload_returns_201_then_200_for_an_identical_replay` at the API) |
| Recall meets a target agreed with the owner | `test_ac_recall_target_is_configurable_placeholder`, `test_recall_target_when_configured_is_compared_to_measured_value` (the target itself is not set) |
| Every answer returns its source references | `test_ac_every_answer_returns_source_references`, `test_ac_every_hit_carries_a_source_citation` |
| Deny by default | `test_ac_roles_without_knowledge_read_are_denied_by_default`, `test_agent_denies_when_no_cleared_source_matches` |
| Failures are reported, never success | `test_ac_failures_are_reported_not_treated_as_success`, `test_pipeline_failure_during_embedding_marks_document_failed`, `test_failed_document_is_retried_when_the_same_bytes_arrive_again` |
| FR1 scan and parse PDF, DOCX, Markdown | `test_scan_accepts_pdf_docx_and_markdown_by_extension_and_magic`, `test_parse_*` |
| FR2 classification stored with each chunk | `test_classify_levels_from_markers_and_pii_types_only`, `test_stored_chunks_are_masked_but_classified_on_raw_text` |
| FR3 chunking with overlap and source references | `test_chunk_respects_target_and_keeps_section_and_page_references` |
| FR4 filter before ranking | `test_classification_filter_can_only_narrow_the_scope` and the clearance tests above |
| FR5 RRF merge and sources | `test_fuse_rrf_sums_reciprocal_ranks_from_both_lists` |

Also covered: the API (status codes, validation, error envelope, Swagger and OpenAPI, every route has a summary and tags),
the MCP tool list and tool calls, masking, the local source adapter (including path traversal refusal), and the labelled
recall mechanism.

UI tests (offline, vitest with jsdom, no backend): `cd ui && npm test` runs **36 tests, all passing**, covering the
glossary (20 terms, each with a location that exists), the check-my-understanding questions (10, four options, one correct
index), the code excerpts (each line is copied from the named file), the About page quotes, the OpenAPI rendering (13 operations
from a fixture of the real `/openapi.json`), the routing of every menu item, and the search and role behaviour on the Overview.
`npm run build` (typecheck and Vite build) passes.

## Not exercised

- **Live compose stack.** `docker compose up --build` was run for the UI pass and the API, PostgreSQL and UI containers became healthy.
  `docker compose config` was run on the compose file. The AWS parts of the stack are not part of that run.
- **PostgresStore.** Its SQL (pgvector distance, `to_tsquery`, HNSW and GIN indexes, `ON CONFLICT` on the partial live-checksum
  index) runs only under compose, not in the offline tests.
- **AWS adapters.** `S3Source` (listing, reading, bounded timeouts and retries) and `BedrockEmbedder` (Titan V2 `invoke_model`)
  need AWS credentials and an account. No test calls AWS.
- **Live recall.** The recall number is measured only on the six-question demo set. The target is not set.
- **Production readiness.** Local tests do not show it. The PRD's Week 3 AWS deployment, dashboards and runbook are not part of this folder.

## Deviations from the PRD and the monorepo folder

- **Standalone.** The monorepo code depends on `agentic-core` (settings, database wrapper, logging), which is not in the
  monorepo folder. This project does not copy it. Settings and storage are local (`app/config.py`, `app/store.py`).
- **Bundled modules.** The monorepo bundles copies of `embeddings.py` (Azure OpenAI) and `rbac.py`. This project does not:
  Azure is excluded by the project conventions, so the embedder is Bedrock Titan V2 at 256 dimensions. The RBAC table is
  reduced to the three roles the PRD names.
- **Parsers.** HTML parsing was dropped because the PRD names PDF, DOCX and Markdown only. The Redis and JWT dependencies were
  dropped for the same reason.
- **LangGraph and LangChain.** Not used. The pipeline is an ordered function with no approval gate, and the agent is one
  retrieval plus one answer, so neither needs a graph or a chain framework.
- **Masking on storage.** The monorepo keeps chunk text as it was. The conventions require masking before storage, so chunks
  are masked after classification. Retrieval therefore shows masked text.
- **Lexical matching.** The monorepo used `websearch_to_tsquery` (AND). This project uses OR over query terms, so natural
  questions still match, and both stores use the same semantics.
- **Recall target.** Left unset as the PRD requires, rather than given a number.
- **Identity.** Tenant and roles come from `X-Tenant-Id` and `X-Roles` headers. The monorepo's RBAC and tenant plumbing is not
  reproduced.

## Check My Understanding

1. **Why is the clearance filter applied in the store query, not after ranking?**
   Answer: If the filter ran after ranking, restricted chunks would still take part in the fusion and could influence which
   cleared chunks are returned. The store filters candidates first, so a chunk above the caller's clearance never reaches
   ranking. The service repeats the filter as a defence in depth.

2. **What does a re-upload of an unchanged file return, and why?**
   Answer: The same document with `created=false`, HTTP 200, and no new chunks. The pipeline keys documents by
   (tenant, collection, sha256) and checks for a live document before scanning. The partial unique index on live checksums
   protects against a race between two identical uploads.

3. **Why does the answer agent deny some questions even when retrieval returns chunks?**
   Answer: Vector search always returns its nearest chunks, even when none is relevant. The agent therefore requires a
   cleared sentence that shares at least two query terms (or all of them for a one-term question) before it answers.
   Otherwise it returns the no-source answer with no sources.

4. **What does reciprocal rank fusion do with a chunk that appears in both lists?**
   Answer: It adds `1 / (k + rank)` from each list. A chunk ranked well in both lists gets a higher score than one ranked
   first in only one list. With k = 60 the scores stay small and comparable. The raw vector and lexical scores are kept in
   the hit for inspection.

5. **Why are classification and masking done in a particular order?**
   Answer: Classification must see the original text, because masking would hide the national-id and card patterns the
   rule depends on. The chunk is then masked before it is stored and embedded, and only finding types are recorded.

6. **Why does the recall endpoint report `meets_target: null` rather than `false`?**
   Answer: The PRD requires the target to be agreed with the knowledge owner before build, and it has not been agreed.
   Reporting `false` would claim a failure against a target that does not exist. `null` shows the measurement without a
   verdict.

7. **Why does a role with no permission get 403 rather than an empty result?**
   Answer: Deny by default is stated explicitly. An empty list would look like a successful search with no matches, which
   would hide a misconfigured role. The 403 names the missing permission, so a caller can tell a permission problem from an
   empty corpus.

8. **Why does the pipeline mark a document `failed` instead of retrying silently?**
   Answer: The PRD says failures are reported, never treated as success. The failed document keeps its step list, so an
   operator can see which step failed. Re-uploading the same bytes after the fix runs the pipeline again, because a failed
   document is not a live document.

## Screenshots

UI screenshots, taken with headless Chrome from the running compose stack (`http://localhost:18024`):

| Page | Screenshot |
|---|---|
| Overview: flows, status cards, question box | [overview.png](docs/screenshots/overview.png) |
| API reference: every operation | [api-reference.png](docs/screenshots/api-reference.png) |
| Knowledge Base: term glossary | [knowledge-glossary.png](docs/screenshots/knowledge-glossary.png) |
| Knowledge Base: About this Project | [knowledge-about.png](docs/screenshots/knowledge-about.png) |
| Knowledge Base: Tools & Frameworks | [knowledge-tools.png](docs/screenshots/knowledge-tools.png) |
| Knowledge Base: Code explainer tab | [knowledge-code.png](docs/screenshots/knowledge-code.png) |
| Check My Understanding | [check-my-understanding.png](docs/screenshots/check-my-understanding.png) |

**Compose verification (31 Dec 2026):** `docker compose up --build` started the API and PostgreSQL containers, and `GET http://localhost:19024/health/live` returned HTTP 200. Statements elsewhere in this README that say the stack was not run describe the original build pass; this check ran afterwards.

![Swagger UI](docs/screenshots/swagger.png)

Swagger UI (`/docs`), captured from the running docker compose stack.

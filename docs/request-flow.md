# Request flow: one document upload and one search

This sequence shows an upload passing through the ingestion steps, and a later hybrid search. Each upload step is recorded in the document's `steps` list, so the UI and operators can see where a failure happened. A duplicate upload (same checksum) returns the live document with `created=false` and HTTP 200.

```mermaid
sequenceDiagram
  participant Client as Knowledge owner
  participant API as app/main.py
  participant Tools as app/tools.py
  participant Pipe as app/ingestion.py
  participant Store as Store (pgvector)
  Client->>API: POST /v1/collections/{id}/documents with X-Tenant-Id, X-Roles
  API->>Tools: upload_document (requires knowledge:write)
  Tools->>Pipe: ingest_document
  Pipe->>Store: get_collection and dimension check
  Pipe->>Pipe: size limit, sha256 checksum
  Pipe->>Store: find_live_document (same checksum)
  alt identical bytes already live
    Store-->>Pipe: existing document
    Pipe-->>API: created=false
    API-->>Client: 200 with the existing document
  else new bytes
    Pipe->>Pipe: scan (type by extension and magic bytes)
    Pipe->>Store: insert_document status processing
    Pipe->>Pipe: parse, normalise, classify, chunk, mask
    Pipe->>Pipe: embed chunks
    Pipe->>Store: replace_chunks in one transaction
    Pipe->>Store: update_document status ready
    Pipe-->>API: created=true
    API-->>Client: 201 with the document and steps
  end
```

```mermaid
sequenceDiagram
  participant Caller as Employee
  participant API as app/main.py
  participant Tools as app/tools.py
  participant Store as Store (pgvector)
  Caller->>API: POST /v1/collections/{id}/search with X-Roles
  API->>Tools: search (requires knowledge:read)
  Tools->>Tools: allowed_classifications from the roles (empty means deny)
  Tools->>Store: vector_search filtered by tenant, collection, ready, allowed levels
  Tools->>Store: lexical_search with the same filters
  Store-->>Tools: vector rows and lexical rows
  Tools->>Tools: fuse_rrf (k = 60), keep top_k
  Tools-->>API: hits with citations
  API-->>Caller: 200 SearchOut
```

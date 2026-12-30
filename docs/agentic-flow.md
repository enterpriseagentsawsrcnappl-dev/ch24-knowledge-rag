# Control flow of the ingestion pipeline (a library, not an agent)

This state diagram shows the document lifecycle driven by `ingest_document` and `_mark_failed` in `app/ingestion.py`, and `tombstone_document` in the store. The steps run in order, and any error moves the document to `failed`. An identical checksum returns the live document without starting again. The pipeline has no approval gate, so it is a plain ordered function and not a LangGraph graph.

```mermaid
stateDiagram-v2
  [*] --> Received
  Received --> Duplicate : same checksum already live
  Received --> Scanning : scan by extension and magic bytes
  Scanning --> Rejected : unsupported, empty or blocked
  Scanning --> Processing : insert document status processing
  Processing --> Parsing : parse PDF, DOCX or Markdown
  Parsing --> Failed : no extractable text
  Parsing --> Normalizing : normalise text
  Normalizing --> Classifying : classify on raw text
  Classifying --> Chunking : chunk with overlap
  Chunking --> Embedding : mask chunks and embed
  Embedding --> Indexing : replace chunks in one transaction
  Indexing --> Ready : publish and status ready
  Parsing --> Failed : error
  Embedding --> Failed : error
  Indexing --> Failed : error
  Ready --> Deleted : delete tombstone
  Duplicate --> [*]
  Rejected --> [*]
  Failed --> [*]
  Deleted --> [*]
  Ready --> [*]
```

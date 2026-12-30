# Architecture: knowledge ingestion and hybrid retrieval

This diagram shows the components of the knowledge platform. The REST routes in `app/main.py` and the MCP server in `app/mcp_server.py` both call the same functions in `app/tools.py`. `app/ingestion.py` holds the pipeline (scan, parse, normalise, classify, chunk, embed, index, publish) and the source adapters. `app/store.py` holds PostgreSQL with pgvector, or an in-memory store for tests. The AWS parts (S3, Bedrock) sit behind adapters and run only when their settings are set.

```mermaid
flowchart LR
  REST["FastAPI app/main.py"] --> Tools["app/tools.py RBAC, search, recall"]
  MCP["MCP server app/mcp_server.py"] --> Tools
  Agent["KnowledgeAgent app/agent.py"] --> Tools
  REST --> Agent
  Tools --> Pipeline["app/ingestion.py pipeline"]
  Pipeline --> Sources["LocalFolderSource or S3Source"]
  Pipeline --> Embed["app/llm.py LocalHashEmbedder or BedrockEmbedder"]
  Tools --> Store["app/store.py Store"]
  Pipeline --> Store
  Store --> PG[("PostgreSQL with pgvector: HNSW cosine, GIN full text")]
  Store -.-> Mem["MemoryStore for unit tests"]
  Embed -.-> Titan["Amazon Bedrock Titan Embeddings V2"]
  Sources -.-> S3["Amazon S3 bucket"]
```

// Code explainer for ch24. Excerpts are copied from the files named in `file`.
// A unit test checks that every excerpt line appears verbatim in the real source file.

export interface CodeSection {
  file: string;
  purpose: string;
  excerpt: string;
}

export const LAYOUT: CodeSection[] = [
  {
    file: 'app/config.py',
    purpose: 'Settings from environment variables with the KNOWLEDGE_ prefix. The recall target is a placeholder and stays unset.',
    excerpt: 'retrieval_recall_target: float | None = None',
  },
  {
    file: 'app/store.py',
    purpose: 'The Store protocol, with MemoryStore for tests and PostgresStore for pgvector. Every method takes tenant_id. The cosine distance is computed in SQL.',
    excerpt: '1 - (k.embedding <=> %(qv)s::vector) AS vector_score',
  },
  {
    file: 'app/llm.py',
    purpose: 'Embedders: LocalHashEmbedder is the offline default. BedrockEmbedder calls Titan V2 and needs AWS.',
    excerpt: 'def embed_query(self, text: str) -> list[float]:',
  },
  {
    file: 'app/ingestion.py',
    purpose: 'The pipeline: scan, parse, normalize, classify, chunk, mask, embed, index, publish. Classification runs before masking.',
    excerpt: 'RANK = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}',
  },
  {
    file: 'app/tools.py',
    purpose: 'The tool layer. REST and MCP both call these functions. Permissions, clearance, search with RRF and recall are here.',
    excerpt: 'ROLE_CLEARANCE: dict[str, str] = {',
  },
  {
    file: 'app/agent.py',
    purpose: 'KnowledgeAgent: one question, one retrieval, one grounded answer. It denies when no cleared sentence shares enough query terms.',
    excerpt: 'needed = min(2, len(set(terms(question))))',
  },
  {
    file: 'app/main.py',
    purpose: 'FastAPI routes, the identity dependency that reads the gateway headers, and the error envelope. Every route has tags, a summary and models.',
    excerpt: 'raise AppError(401, "UNAUTHENTICATED", "X-Tenant-Id and X-Principal-Id headers are required")',
  },
  {
    file: 'app/mcp_server.py',
    purpose: 'FastMCP server with four tools. knowledge.upload is the only write, and it runs only from an explicit call.',
    excerpt: 'def knowledge_upload(tenant_id: str, principal_id: str, roles: list[str], collection_id: str, file_name: str,',
  },
  {
    file: 'app/seed.py',
    purpose: 'Synthetic demo policies, one per level, and the six-question labelled set used by the recall endpoint.',
    excerpt: 'DEMO_COLLECTION = "company-policies"',
  },
];

export const REQUEST_FLOW: { step: string; file: string; excerpt: string }[] = [
  {
    step: '1. The gateway sets the identity headers. The route reads them; the body never supplies a tenant or roles.',
    file: 'app/main.py',
    excerpt: 'roles = tuple(r.strip() for r in request.headers.get("X-Roles", "").split(",") if r.strip())',
  },
  {
    step: '2. The tool checks the permission. A missing permission raises 403.',
    file: 'app/tools.py',
    excerpt: 'raise AppError(403, "FORBIDDEN", f"Missing permission {permission}")',
  },
  {
    step: '3. Search computes the allowed levels and the query vector, then runs vector and full-text search in the store.',
    file: 'app/tools.py',
    excerpt: 'vector_rows = store.vector_search(principal.tenant_id, collection_id, allowed, query_vector, limit)',
  },
  {
    step: '4. Reciprocal rank fusion adds 1 / (k + rank) for each list that returned the chunk.',
    file: 'app/tools.py',
    excerpt: 'entry["_rrf"] += 1.0 / (rrf_k + rank)',
  },
  {
    step: '5. The agent keeps the best cleared sentence and answers only when it shares enough query terms.',
    file: 'app/agent.py',
    excerpt: 'if best_hit is None or best_overlap < needed:',
  },
  {
    step: '6. Upload enforces the size limit before decoding the base64 body.',
    file: 'app/main.py',
    excerpt: 'if len(body.content_base64) > settings.max_upload_bytes * 4 // 3 + 4:',
  },
];

// Term glossary for ch24. Every entry names where the term appears in the Python code
// (file and symbol), so a reader can check the definition against the source.

export interface GlossaryTerm {
  term: string;
  definition: string;
  location: string;
}

export const GLOSSARY: GlossaryTerm[] = [
  {
    term: 'Clearance',
    definition:
      'The highest classification level a role may retrieve. Employees are cleared to internal, knowledge owners and data governance to confidential. Nothing is cleared to restricted in this demo.',
    location: 'app/tools.py: ROLE_CLEARANCE and allowed_classifications()',
  },
  {
    term: 'Classification level',
    definition:
      'One of four ordered sensitivity labels: public, internal, confidential, restricted. Each document and each chunk stores its label.',
    location: 'app/ingestion.py: RANK and LEVELS',
  },
  {
    term: 'Classification marker',
    definition:
      'Explicit text in a document (RESTRICTED, CONFIDENTIAL or INTERNAL ONLY) that sets its level. Classification reads the raw text, before masking.',
    location: 'app/ingestion.py: _MARKERS and classify()',
  },
  {
    term: 'Masking',
    definition:
      'Partly hiding card-like numbers (only the last four digits stay), national-id patterns, email addresses and phone numbers before chunks are stored and before any reply is sent. Only the finding type is recorded, never the value.',
    location: 'app/ingestion.py: mask_sensitive() and the _CARD, _SSN, _EMAIL and _PHONE patterns',
  },
  {
    term: 'Chunk',
    definition:
      'A slice of a document used for retrieval. The target size is 800 characters, and 120 characters of the previous chunk are repeated at the start of the next one.',
    location: 'app/ingestion.py: chunk_segments(); settings chunk_target and chunk_overlap in app/config.py',
  },
  {
    term: 'Citation',
    definition:
      'The source reference shown with each hit and answer: the file name, the page when known, and the section heading when known.',
    location: 'app/tools.py: citation()',
  },
  {
    term: 'Embedding',
    definition:
      'A fixed-length vector that represents the meaning of a text. The default local embedder produces 256-dimensional vectors. The Bedrock embedder is the AWS option and is not exercised offline.',
    location: 'app/llm.py: LocalHashEmbedder, BedrockEmbedder, build_embedder()',
  },
  {
    term: 'Vector search (cosine)',
    definition:
      'Retrieval that ranks chunks by the cosine distance between the query vector and the chunk vectors. PostgreSQL uses the pgvector operator <=> with an HNSW index.',
    location: 'app/store.py: PostgresStore.vector_search() and MemoryStore.vector_search()',
  },
  {
    term: 'Full-text (lexical) search',
    definition:
      'Retrieval by matching query terms in the chunk text. PostgreSQL uses to_tsquery with OR over the terms, scored by ts_rank_cd, with a GIN index.',
    location: 'app/store.py: PostgresStore.lexical_search() and MemoryStore.lexical_search()',
  },
  {
    term: 'Reciprocal rank fusion (RRF)',
    definition:
      'A merge of ranked lists. Each chunk scores the sum of 1 / (k + rank) over the lists that returned it. The constant k is 60 by default.',
    location: 'app/tools.py: fuse_rrf(); settings rrf_k in app/config.py',
  },
  {
    term: 'Clearance filter before ranking',
    definition:
      'The store only returns candidate chunks whose classification the caller may read, so restricted chunks never take part in ranking. The tools layer repeats the check as defence in depth.',
    location: 'app/tools.py: search(); the allowed list passed to Store.vector_search and Store.lexical_search',
  },
  {
    term: 'Tenant scope',
    definition:
      'The tenant identifier that every store query filters on. It comes from the X-Tenant-Id gateway header, never from the request body.',
    location: 'app/main.py: get_principal(); tenant_id argument of every method in app/store.py',
  },
  {
    term: 'Deny by default',
    definition:
      'A missing permission returns 403 with the permission name, and a role with no clearance returns no chunks. An empty result is never used to hide a permission problem.',
    location: 'app/tools.py: require(), permissions_for(); app/errors.py: AppError',
  },
  {
    term: 'Idempotent replay',
    definition:
      'Uploading the same bytes again in the same collection returns the existing live document with created=false (HTTP 200) and writes no new chunks. The key is the SHA-256 checksum.',
    location: 'app/ingestion.py: ingest_document(); store.find_live_document()',
  },
  {
    term: 'Ingestion step',
    definition:
      'One stage of the pipeline: scan, parse, normalize, classify, chunk, embed, index or publish. Each step is recorded with its status and duration so a failure can be located.',
    location: 'app/ingestion.py: STEP_NAMES and _timed()',
  },
  {
    term: 'Tombstone',
    definition:
      'A soft delete. The document keeps its record with status deleted, and its chunks are removed from search.',
    location: 'app/tools.py: delete_document(); app/store.py: tombstone_document()',
  },
  {
    term: 'Source adapter',
    definition:
      'An object source that lists and reads files for the scan endpoint: a local folder (LocalFolderSource) or an S3 bucket (S3Source). Both sit behind the ObjectSource protocol.',
    location: 'app/ingestion.py: ObjectSource, LocalFolderSource, S3Source, build_source()',
  },
  {
    term: 'Recall at k',
    definition:
      'The share of labelled questions whose expected document appears among the top k hits. Questions above the caller clearance are out of scope and not counted.',
    location: 'app/tools.py: evaluate_recall(); app/seed.py: LABELLED_QUESTIONS',
  },
  {
    term: 'Recall target (placeholder)',
    definition:
      'The agreed minimum recall. It is unset by default, so the recall endpoint reports meets_target as null. The PRD requires the knowledge owner to set it before build.',
    location: 'app/config.py: retrieval_recall_target (env KNOWLEDGE_RETRIEVAL_RECALL_TARGET)',
  },
  {
    term: 'Grounded answer',
    definition:
      'An answer built only from a cleared chunk, with its citation attached. If no cleared sentence shares enough query terms, the agent returns the no-source answer instead.',
    location: 'app/agent.py: KnowledgeAgent.answer(), select_sentences()',
  },
];

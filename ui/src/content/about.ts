// About this project. Statements are checked against the README and the code in ../../app.
// The "not exercised" list is quoted from the README section of the same name.

export const PRD_PATH = 'PRDs/PRD-CH24-KNOWLEDGE-RAG.md';
export const PRD_TITLE = 'PRD-CH24-KNOWLEDGE-RAG: Enterprise Knowledge Ingestion and Hybrid Retrieval';

export const PURPOSE =
  'A shared knowledge platform for enterprise documents. It ingests PDF, DOCX and Markdown files (scan, parse, normalise, classify, chunk, embed), stores each chunk with its sensitivity label and source reference, and answers questions with hybrid retrieval: pgvector cosine search plus full-text search, merged with reciprocal rank fusion.';

export const IMPLEMENTED: string[] = [
  'Collections and document upload as base64 JSON, with 201 for a new document and 200 for an identical replay.',
  'Scan of a configured source: a local folder, or an S3 bucket behind an adapter.',
  'Parsing of PDF (pypdf), DOCX (python-docx) and Markdown.',
  'Classification into public, internal, confidential and restricted, from markers and card, national-id, email and phone patterns.',
  'Masking of stored chunks and replies, with finding types recorded instead of values.',
  'Chunking with overlap and page or section references.',
  'Hybrid search: pgvector cosine (HNSW) plus full-text search (GIN), merged with reciprocal rank fusion.',
  'Clearance applied in the store query before ranking, and repeated in the tools layer.',
  'A grounded answer agent that returns sources, or the no-source answer.',
  'Governance counts per classification level and a recall@k endpoint with a placeholder target.',
  'An MCP server (FastMCP) exposing collections, search, answer and upload over the same tools.',
  'Offline unit tests (pytest), and a docker compose stack with the API and PostgreSQL 16 with pgvector.',
];

// Quoted from README.md, section "Not exercised".
export const NOT_EXERCISED: string[] = [
  'Live compose stack. `docker compose up --build` was run for the UI pass and the API, PostgreSQL and UI containers became healthy. `docker compose config` was run on the compose file. The AWS parts of the stack are not part of that run.',
  'PostgresStore. Its SQL (pgvector distance, `to_tsquery`, HNSW and GIN indexes, `ON CONFLICT` on the partial live-checksum index) runs only under compose, not in the offline tests.',
  'AWS adapters. `S3Source` (listing, reading, bounded timeouts and retries) and `BedrockEmbedder` (Titan V2 `invoke_model`) need AWS credentials and an account. No test calls AWS.',
  'Live recall. The recall number is measured only on the six-question demo set. The target is not set.',
  'Production readiness. Local tests do not show it. The PRD\'s Week 3 AWS deployment, dashboards and runbook are not part of this folder.',
];

export type CriterionStatus = 'Met offline' | 'Placeholder' | 'Not run';

export interface Criterion {
  criterion: string;
  status: CriterionStatus;
  evidence: string;
}

export const ACCEPTANCE: Criterion[] = [
  {
    criterion: 'No returned chunk exceeds the caller\'s clearance',
    status: 'Met offline',
    evidence: 'test_ac_no_returned_chunk_exceeds_clearance and two related clearance tests in tests/unit/test_tools.py',
  },
  {
    criterion: 'Re-ingesting an unchanged document creates no duplicate chunks',
    status: 'Met offline',
    evidence: 'test_ac_reingest_unchanged_document_creates_no_duplicate_chunks in tests/unit/test_ingestion.py',
  },
  {
    criterion: 'Recall on a labelled question set meets a target agreed with the knowledge owner',
    status: 'Placeholder',
    evidence:
      'The target is not agreed. KNOWLEDGE_RETRIEVAL_RECALL_TARGET is unset, so the recall endpoint reports meets_target as null. The recall endpoint reports the measured value with no verdict.',
  },
  {
    criterion: 'Every answer returns its source references',
    status: 'Met offline',
    evidence: 'test_ac_every_answer_returns_source_references in tests/unit/test_agent.py',
  },
];

// Response shapes used by the pages. They mirror the Pydantic models in app/main.py
// (see the OpenAPI document served at /openapi.json for the full schema).

export interface BuildMeta {
  status: string;
  embedding_provider: string;
  embedding_model: string;
  embedding_dimensions: number;
  store: string;
  retrieval_recall_target: number | null;
}

export interface Collection {
  id: string;
  name: string;
  embedding_dimensions: number;
  document_count: number;
  chunk_count: number;
  created_at: string;
}

export interface Hit {
  chunk_id: string;
  document_id: string;
  file_name: string;
  chunk_index: number;
  page: number | null;
  section: string | null;
  score: number;
  vector_score: number;
  lexical_score: number;
  content: string;
  classification: string;
  citation: string;
}

export interface SearchResult {
  query: string;
  retrieval: string;
  hits: Hit[];
}

export interface ErrorEnvelope {
  code: string;
  message: string;
}

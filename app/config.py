"""Runtime settings, read from environment variables (12-factor)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KNOWLEDGE_", extra="ignore")

    database_url: str | None = None           # None: in-memory store (tests, local demo)
    embedding_provider: str = "local"         # "local" (offline hashing) or "bedrock" (Amazon Titan via Bedrock)
    embedding_dimensions: int = 256           # must match the pgvector column and the embedder output
    bedrock_embedding_model_id: str = "amazon.titan-embed-text-v2:0"
    aws_region: str = "us-east-1"

    max_upload_bytes: int = 5_000_000
    chunk_target: int = 800                   # characters per chunk
    chunk_overlap: int = 120                  # characters carried into the next chunk
    rrf_k: int = 60                           # reciprocal rank fusion constant
    candidate_multiplier: int = 4             # each retriever returns top_k * multiplier candidates

    local_source_root: str | None = None      # folder scanned by the local source adapter
    s3_bucket: str | None = None              # bucket scanned by the S3 source adapter (AWS, not exercised offline)
    aws_timeout_seconds: float = 10.0         # bounded connect and read timeout for AWS calls
    aws_max_attempts: int = 3                 # bounded retries for AWS calls

    # PLACEHOLDER: the recall target is agreed with the knowledge owner before build (PRD section 8).
    # Leave unset (None) until it is agreed; the recall endpoint then reports the measured value
    # and marks the target as not set. Set KNOWLEDGE_RETRIEVAL_RECALL_TARGET to a fraction, e.g. 0.8.
    retrieval_recall_target: float | None = None
    recall_k: int = 5                         # k used by the recall evaluation


@lru_cache
def get_settings() -> Settings:
    return Settings()

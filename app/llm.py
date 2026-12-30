"""Embedding model adapters. Both return L2-normalised vectors of the same dimensionality.

LocalHashEmbedder is deterministic and offline (default, tests, demo). It is a feature-hashing
embedder over unigrams and bigrams, not a neural model, and /v1/meta says so.
BedrockEmbedder calls Amazon Titan Text Embeddings V2 through Bedrock when
KNOWLEDGE_EMBEDDING_PROVIDER=bedrock. It needs AWS credentials and is not exercised offline.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from typing import Protocol

from app.config import Settings
from app.store import terms


class Embedder(Protocol):
    model_name: str
    dimensions: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


def _normalise(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class LocalHashEmbedder:
    model_name = "local-hash-v1"

    def __init__(self, dimensions: int = 256) -> None:
        self.dimensions = dimensions

    def _vector(self, text: str) -> list[float]:
        tokens = terms(text)
        feats: Counter[str] = Counter(tokens)
        feats.update(f"{a}_{b}" for a, b in zip(tokens, tokens[1:]))
        vec = [0.0] * self.dimensions
        for feature, count in feats.items():
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vec[index] += sign * (1.0 + math.log(count))
        return _normalise(vec)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class BedrockEmbedder:
    """Amazon Titan Text Embeddings V2 through the Bedrock runtime. Bounded timeouts and retries."""

    def __init__(self, settings: Settings) -> None:
        import boto3
        from botocore.config import Config

        self.model_name = settings.bedrock_embedding_model_id
        self.dimensions = settings.embedding_dimensions
        self._client = boto3.client(
            "bedrock-runtime",
            region_name=settings.aws_region,
            config=Config(connect_timeout=settings.aws_timeout_seconds, read_timeout=settings.aws_timeout_seconds,
                          retries={"max_attempts": settings.aws_max_attempts, "mode": "standard"}),
        )

    def _one(self, text: str) -> list[float]:
        resp = self._client.invoke_model(
            modelId=self.model_name,
            body=json.dumps({"inputText": text, "dimensions": self.dimensions, "normalize": True}),
            contentType="application/json",
            accept="application/json",
        )
        return _normalise(json.loads(resp["body"].read())["embedding"])

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._one(text)


def build_embedder(settings: Settings) -> Embedder:
    if settings.embedding_provider == "bedrock":
        return BedrockEmbedder(settings)
    return LocalHashEmbedder(settings.embedding_dimensions)

import pytest

from app.agent import KnowledgeAgent
from app.config import Settings
from app.llm import LocalHashEmbedder
from app.seed import demo_collection_id, seed_demo
from app.store import MemoryStore


@pytest.fixture
def settings():
    return Settings(embedding_dimensions=256, max_upload_bytes=1_000_000, chunk_target=800, chunk_overlap=120)


@pytest.fixture
def embedder(settings):
    return LocalHashEmbedder(settings.embedding_dimensions)


@pytest.fixture
def store(settings):
    return MemoryStore(settings.embedding_dimensions)


@pytest.fixture
def seeded(store, embedder, settings):
    seed_demo(store, embedder, settings)
    return {"store": store, "collection_id": demo_collection_id(store)}


@pytest.fixture
def agent(store, embedder, settings):
    return KnowledgeAgent(store, embedder, settings)

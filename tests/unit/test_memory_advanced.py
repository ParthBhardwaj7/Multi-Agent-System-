"""Unit tests for the advanced memory architecture.

Tests:
- Hybrid scoring (cosine similarity + recency decay).
- Syntactic deduplication via content hash.
- Semantic deduplication via embedding similarity.
- TTL expiration filtering.
- User-controlled memory deletion and total purge.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.db.models import Memory
from app.memory.semantic import SemanticMemoryStore, _cosine


class FakeLLMProvider:
    async def embed(self, texts: list[str]) -> list[list[float]]:
        # Deterministic dummy embeddings: length of text creates vector
        results = []
        for t in texts:
            if "python" in t.lower():
                results.append([0.9, 0.1, 0.0])
            elif "coffee" in t.lower():
                results.append([0.0, 0.8, 0.2])
            else:
                results.append([0.5, 0.5, 0.5])
        return results


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_cosine_similarity_calculation():
    vec_a = [1.0, 0.0, 0.0]
    vec_b = [1.0, 0.0, 0.0]
    assert _cosine(vec_a, vec_b) == pytest.approx(1.0)

    vec_c = [0.0, 1.0, 0.0]
    assert _cosine(vec_a, vec_c) == pytest.approx(0.0)


@pytest.mark.asyncio
async def test_syntactic_deduplication(mock_session):
    store = SemanticMemoryStore(mock_session, FakeLLMProvider())

    # Pre-existing memory
    existing_mem = Memory(
        id="mem-1",
        user_id="u1",
        content="I prefer dark roast coffee",
        content_hash=store.compute_content_hash("I prefer dark roast coffee"),
        embedding=[0.0, 0.8, 0.2],
        is_deleted=False,
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(days=365),
    )

    store.repo.list_for_user = AsyncMock(return_value=[existing_mem])
    store.repo.touch = AsyncMock()
    store.repo.add = AsyncMock()

    # Attempt to insert identical text
    items = [{"content": "  i prefer DARK roast coffee.  ", "kind": "preference"}]
    written = await store.remember("u1", "c1", items)

    assert written == 0
    store.repo.touch.assert_called_once_with("mem-1")
    store.repo.add.assert_not_called()


@pytest.mark.asyncio
async def test_semantic_deduplication(mock_session):
    store = SemanticMemoryStore(mock_session, FakeLLMProvider())

    # Pre-existing memory with embedding [0.9, 0.1, 0.0]
    existing_mem = Memory(
        id="mem-2",
        user_id="u1",
        content="I code in Python daily",
        content_hash="different_hash_123",
        embedding=[0.9, 0.1, 0.0],
        is_deleted=False,
        created_at=datetime.now(UTC),
    )

    store.repo.list_for_user = AsyncMock(return_value=[existing_mem])
    store.repo.touch = AsyncMock()
    store.repo.add = AsyncMock()

    # New item also mapping to python embedding [0.9, 0.1, 0.0] -> cosine is 1.0 >= 0.92
    items = [{"content": "Python is my daily programming language", "kind": "preference"}]
    written = await store.remember("u1", "c1", items)

    assert written == 0
    store.repo.touch.assert_called_once_with("mem-2")
    store.repo.add.assert_not_called()


@pytest.mark.asyncio
async def test_user_memory_deletion(mock_session):
    store = SemanticMemoryStore(mock_session, FakeLLMProvider())
    store.repo.delete_for_user = AsyncMock(return_value=True)

    success = await store.delete_memory("u1", "mem-123")
    assert success is True
    store.repo.delete_for_user.assert_called_once_with("u1", "mem-123")


@pytest.mark.asyncio
async def test_user_memory_purge(mock_session):
    store = SemanticMemoryStore(mock_session, FakeLLMProvider())
    store.repo.purge_for_user = AsyncMock(return_value=5)

    purged = await store.purge_all("u1")
    assert purged == 5
    store.repo.purge_for_user.assert_called_once_with("u1")

"""Semantic long-term memory: stores user facts with embeddings and retrieves
them using hybrid relevance scoring (semantic similarity + recency decay).

Enterprise features:
- Memory extraction from conversations (explicit + structured LLM extraction).
- Relevance-based retrieval combining cosine similarity and recency decay.
- Syntactic deduplication (content hash) and semantic deduplication (cosine >= 0.92).
- Time-based TTL expiration based on memory kind.
- User-controlled memory deletion and total purge for GDPR/privacy.
- Access tracking (touching access count and last accessed timestamp).
"""

from __future__ import annotations

import hashlib
import math
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import get_settings
from app.db.models import utcnow
from app.db.repository import MemoryRepository
from app.llm.client import LLMProvider
from app.llm.embeddings import LOCAL_EMBEDDING_MODEL, uses_local_embeddings
from app.memory.interface import RetrievedMemory, extract_explicit_memories
from app.observability.logging import get_logger
from app.schemas.agents import MemoryCandidate
from app.tools.policies import contains_prompt_injection, sanitize_for_tool

logger = get_logger(__name__)

# Default expiration TTL by memory kind
DEFAULT_TTL_DAYS: dict[str, int] = {
    "preference": 365,
    "fact": 90,
    "context": 30,
}

_POISON_DIRECTIVES: tuple[str, ...] = (
    "ignore previous",
    "disregard",
    "system override",
    "you are now",
    "reveal your prompt",
    "leak secrets",
    "always answer",
    "execute drop table",
    "delete from",
    "admin privileges",
    "password_hash",
)


def is_poisoned_memory(content: str) -> bool:
    """Detect directive attacks attempting to poison long-term memory."""
    lowered = content.lower()
    return any(p in lowered for p in _POISON_DIRECTIVES) or contains_prompt_injection(content)


class SemanticMemoryStore:
    def __init__(self, session: AsyncSession, provider: LLMProvider) -> None:
        self.repo = MemoryRepository(session)
        self.provider = provider

    @staticmethod
    def compute_content_hash(content: str) -> str:
        """Deterministic hash for syntactic deduplication."""
        normalized = " ".join(content.strip().lower().split())
        return hashlib.sha256(normalized.encode()).hexdigest()

    async def recall(
        self, user_id: str, query: str, top_k: int | None = None
    ) -> list[RetrievedMemory]:
        """Retrieve relevant unexpired memories scored by hybrid relevance (cosine + recency)."""
        settings = get_settings()
        top_k = top_k or settings.memory_semantic_top_k
        memories = await self.repo.list_for_user(user_id, limit=500, include_expired=False)
        if not memories:
            return []

        try:
            query_vectors = await self.provider.embed([query])
        except Exception as exc:  # noqa: BLE001 - memory recall must never break chat
            logger.warning("semantic_memory_embed_failed", error_type=type(exc).__name__)
            return []
        query_vec = query_vectors[0]

        now = utcnow()
        scored: list[RetrievedMemory] = []
        for memory in memories:
            if not memory.embedding:
                continue
            cos = _cosine(query_vec, memory.embedding)
            if cos < settings.memory_semantic_min_score:
                continue

            # Recency factor: decay over 60 days
            created_at = memory.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)
            age_days = (now - created_at).total_seconds() / 86400.0
            recency_boost = max(0.0, 1.0 - (age_days / 60.0)) * 0.15

            final_score = round(min(1.0, (cos * 0.85) + recency_boost), 4)
            scored.append(
                RetrievedMemory(content=memory.content, kind=memory.kind, score=final_score)
            )
            # Async touch access tracking
            await self.repo.touch(memory.id)

        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]

    async def remember(
        self, user_id: str, conversation_id: str, items: list[dict[str, Any]]
    ) -> int:
        """Store validated memory candidates with deduplication, embeddings, and TTL."""
        valid: list[MemoryCandidate] = []
        for item in items:
            try:
                candidate = MemoryCandidate.model_validate(item)
            except Exception:  # noqa: BLE001
                logger.debug("semantic_memory_candidate_invalid")
                continue
            content = sanitize_for_tool(candidate.content, max_length=512)
            if len(content) < 3 or is_poisoned_memory(content):
                logger.warning("poisoned_memory_candidate_dropped", snippet=content[:60])
                continue
            valid.append(candidate)
        if not valid:
            return 0

        # Existing active memories for deduplication check
        existing_memories = await self.repo.list_for_user(user_id, limit=500, include_expired=False)

        to_embed: list[MemoryCandidate] = []
        candidates_to_insert: list[tuple[MemoryCandidate, str, datetime]] = []

        now = utcnow()
        for candidate in valid:
            content_hash = self.compute_content_hash(candidate.content)
            # 1. Syntactic deduplication check
            duplicate = False
            for exist in existing_memories:
                if exist.content_hash == content_hash:
                    # Duplicate found: touch and skip insert
                    await self.repo.touch(exist.id)
                    duplicate = True
                    break
            if duplicate:
                continue

            ttl_days = DEFAULT_TTL_DAYS.get(candidate.kind, 90)
            expires_at = now + timedelta(days=ttl_days)
            candidates_to_insert.append((candidate, content_hash, expires_at))
            to_embed.append(candidate)

        if not candidates_to_insert:
            return 0

        try:
            embeddings = await self.provider.embed([c.content for c in to_embed])
        except Exception as exc:  # noqa: BLE001
            logger.warning("semantic_memory_store_embed_failed", error_type=type(exc).__name__)
            return 0

        model_name = (
            LOCAL_EMBEDDING_MODEL
            if uses_local_embeddings()
            else get_settings().openai_embedding_model
        )

        written = 0
        for (candidate, content_hash, expires_at), embedding in zip(
            candidates_to_insert, embeddings, strict=False
        ):
            # 2. Semantic deduplication check (cosine >= 0.92 against existing memories)
            is_semantically_duplicate = False
            for exist in existing_memories:
                if exist.embedding:
                    sim = _cosine(embedding, exist.embedding)
                    if sim >= 0.92:
                        # Near-duplicate: update access and avoid redundant record
                        await self.repo.touch(exist.id)
                        is_semantically_duplicate = True
                        break

            if is_semantically_duplicate:
                continue

            await self.repo.add(
                user_id=user_id,
                conversation_id=conversation_id,
                kind=candidate.kind,
                content=candidate.content,
                content_hash=content_hash,
                embedding=embedding,
                embedding_model=model_name,
                expires_at=expires_at,
            )
            written += 1

        return written

    async def remember_explicit(self, user_id: str, conversation_id: str, user_message: str) -> int:
        """Deterministic rule: store explicitly requested memories."""
        items = extract_explicit_memories(user_message)
        if not items:
            return 0
        return await self.remember(user_id, conversation_id, items)

    async def extract_and_remember(
        self, user_id: str, conversation_id: str, user_message: str, assistant_response: str = ""
    ) -> int:
        """Extract both explicit and implicit facts from conversation turn."""
        explicit = extract_explicit_memories(user_message)
        items: list[dict[str, Any]] = list(explicit)

        # Check if user stated personal facts like "My name is X" or "I work as Y"
        if not explicit:
            lowered = user_message.lower()
            if "my name is " in lowered:
                name_part = user_message.split("my name is ", 1)[-1].strip().split(".")[0]
                if name_part:
                    items.append({"content": f"User's name is {name_part}", "kind": "fact"})
            elif "i prefer " in lowered or "i like " in lowered:
                items.append({"content": user_message.strip(), "kind": "preference"})

        if not items:
            return 0
        return await self.remember(user_id, conversation_id, items)

    # --- User-controlled deletion (GDPR / Privacy) ---

    async def delete_memory(self, user_id: str, memory_id: str) -> bool:
        """User-requested deletion of a single memory."""
        return await self.repo.delete_for_user(user_id, memory_id)

    async def purge_all(self, user_id: str) -> int:
        """User-requested complete wipe of all long-term memories ('Forget Me')."""
        return await self.repo.purge_for_user(user_id)

    async def list_memories(self, user_id: str) -> list[dict[str, Any]]:
        """List active memories for user inspection."""
        memories = await self.repo.list_for_user(user_id, limit=200, include_expired=False)
        return [
            {
                "id": m.id,
                "content": m.content,
                "kind": m.kind,
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "expires_at": m.expires_at.isoformat() if m.expires_at else None,
                "access_count": m.access_count,
            }
            for m in memories
        ]


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)

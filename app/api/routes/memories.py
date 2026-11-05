"""User-controlled memory management routes (GDPR / Privacy controls)."""


from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.dependencies import CurrentUser, RateLimitedDeps, SessionDep, get_llm_provider
from app.memory.semantic import SemanticMemoryStore

router = APIRouter(prefix="/v1/memories", tags=["memories"])


class MemoryItemResponse(BaseModel):
    id: str
    content: str
    kind: str
    created_at: str | None = None
    expires_at: str | None = None
    access_count: int = 0


class MemoryListResponse(BaseModel):
    memories: list[MemoryItemResponse]
    total: int


class MemoryDeleteResponse(BaseModel):
    deleted: bool
    purged_count: int | None = None


@router.get("", response_model=MemoryListResponse)
async def list_memories(
    session: SessionDep,
    current_user: CurrentUser,
    _: RateLimitedDeps,
) -> MemoryListResponse:
    """List all active, unexpired memories stored for the authenticated user."""
    store = SemanticMemoryStore(session, get_llm_provider())
    items = await store.list_memories(current_user.user_id)
    return MemoryListResponse(
        memories=[MemoryItemResponse(**item) for item in items],
        total=len(items),
    )


@router.delete("/{memory_id}", response_model=MemoryDeleteResponse)
async def delete_memory(
    memory_id: str,
    session: SessionDep,
    current_user: CurrentUser,
    _: RateLimitedDeps,
) -> MemoryDeleteResponse:
    """Delete a specific memory by ID."""
    store = SemanticMemoryStore(session, get_llm_provider())
    deleted = await store.delete_memory(current_user.user_id, memory_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found or does not belong to user",
        )
    await session.commit()
    return MemoryDeleteResponse(deleted=True)


@router.delete("", response_model=MemoryDeleteResponse)
async def purge_all_memories(
    session: SessionDep,
    current_user: CurrentUser,
    _: RateLimitedDeps,
) -> MemoryDeleteResponse:
    """Purge all long-term memories for the authenticated user ('Forget Me')."""
    store = SemanticMemoryStore(session, get_llm_provider())
    count = await store.purge_all(current_user.user_id)
    await session.commit()
    return MemoryDeleteResponse(deleted=True, purged_count=count)

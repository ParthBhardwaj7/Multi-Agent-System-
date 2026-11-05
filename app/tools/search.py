"""External search tool backed by RobustTool.

Features:
- Pydantic input and output validation.
- Per-tool execution timeouts.
- Tenacity exponential backoff retries on transient errors.
- Idempotency caching.
- Tool execution audit logging.
- Fallback to safe structured SearchResult without fabrications.
"""

from typing import Literal

import httpx
from pydantic import BaseModel, Field

from app.config.settings import get_settings
from app.core.errors import ToolError
from app.observability.logging import get_logger
from app.schemas.agents import SearchCitation, SearchResult
from app.tools.base import RobustTool, ToolContext

logger = get_logger(__name__)

_ALLOWED_URL_SCHEMES = ("https",)


class SearchInput(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    max_results: int = Field(default=5, ge=1, le=20)


class SearchTool(RobustTool[SearchInput, SearchResult]):
    """HTTP search client for Tavily-compatible search APIs with full robustness layer."""

    name = "search"
    args_schema = SearchInput
    return_schema = SearchResult

    def __init__(self, api_url: str | None = None, api_key: str | None = None) -> None:
        settings = get_settings()
        self.api_url = api_url or settings.search_api_url
        self.api_key = api_key if api_key is not None else settings.search_api_key
        self.timeout_seconds = settings.search_timeout_seconds
        self.max_retries = settings.search_max_retries
        self.idempotent = True
        self.idempotency_ttl_seconds = 600
        self._client: httpx.AsyncClient | None = None

    @property
    def available(self) -> bool:
        return bool(self.api_key) and self.api_url.startswith(_ALLOWED_URL_SCHEMES)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=self.timeout_seconds,
                headers={"Authorization": f"Bearer {self.api_key}"} if self.api_key else {},
                follow_redirects=False,
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()

    async def _execute_impl(
        self, context: ToolContext, validated_input: SearchInput
    ) -> SearchResult:
        query = validated_input.query
        max_results = validated_input.max_results

        if not self.available:
            return SearchResult(status="unavailable", query=query, error_type="not_configured")

        client = await self._get_client()
        payload = {"query": query, "max_results": max_results, "search_depth": "basic"}

        response = await client.post(self.api_url, json=payload)
        if response.status_code == 429 or response.status_code >= 500:
            raise ToolError(f"search transient http {response.status_code}", retryable=True)
        if response.status_code >= 400:
            raise ToolError(f"search client error http {response.status_code}", retryable=False)

        data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get("results", []), list):
            raise ToolError("search returned malformed payload", retryable=False)

        results: list[SearchCitation] = []
        for item in data.get("results", [])[:max_results]:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url", ""))
            if not url.startswith(_ALLOWED_URL_SCHEMES):
                continue
            results.append(
                SearchCitation(
                    title=str(item.get("title", ""))[:300],
                    url=url,
                    snippet=str(item.get("content", ""))[:1000],
                )
            )

        status: Literal["ok", "empty"] = "ok" if results else "empty"
        return SearchResult(status=status, query=query, citations=results)

    async def search(
        self,
        query: str,
        max_results: int = 5,
        context: ToolContext | None = None,
    ) -> SearchResult:
        """Backward-compatible wrapper executing the robust tool pipeline."""
        ctx = context or ToolContext()
        inp = SearchInput(query=query, max_results=max_results)
        try:
            return await self.run(ctx, inp)
        except Exception as exc:  # noqa: BLE001
            error_type = (
                "unavailable" if isinstance(exc, ToolError) and not exc.retryable else "error"
            )
            return SearchResult(status="error", query=query, error_type=error_type)

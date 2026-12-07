import logging
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.tools.types import ToolError, ToolExecutionContext

logger = logging.getLogger(__name__)


class WebSearchModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WebSearchInput(WebSearchModel):
    query: str = Field(min_length=3, max_length=500)
    max_results: int = Field(default=3, ge=1, le=5)


class WebSearchResult(WebSearchModel):
    title: str = Field(min_length=1, max_length=300)
    url: str = Field(min_length=1, max_length=2048)
    content: str = Field(max_length=2000)
    score: float | None = Field(default=None, ge=0, le=1)


class WebSearchOutput(WebSearchModel):
    provider: Literal["tavily"] = "tavily"
    query: str
    results: list[WebSearchResult] = Field(max_length=5)


async def search_public_web(
    context: ToolExecutionContext,
    arguments: WebSearchInput,
) -> WebSearchOutput:
    settings = get_settings()
    if settings.tavily_api_key is None or not settings.tavily_api_key.get_secret_value():
        raise ToolError(
            code="web_search_not_configured",
            detail="The public web-search provider is not configured.",
        )
    max_results = min(arguments.max_results, settings.tavily_max_results)
    try:
        raw = await _execute_tavily_search(
            query=arguments.query,
            max_results=max_results,
            api_key=settings.tavily_api_key.get_secret_value(),
            timeout_seconds=settings.tool_default_timeout_seconds,
        )
    except ToolError:
        raise
    except Exception as error:
        logger.exception(
            "tavily_search_failed",
            extra={"workflow_id": context.workflow_id},
        )
        raise ToolError(
            code="web_search_unavailable",
            detail="The public web-search provider is temporarily unavailable.",
        ) from error
    if not isinstance(raw, dict):
        raise ToolError(
            code="web_search_invalid_response",
            detail="The public web-search provider returned an invalid response.",
        )
    if raw.get("error") is not None:
        logger.warning(
            "tavily_search_error_response",
            extra={"error_type": type(raw["error"]).__name__},
        )
        raise ToolError(
            code="web_search_unavailable",
            detail="The public web-search provider is temporarily unavailable.",
        )
    results = raw.get("results")
    if not isinstance(results, list):
        raise ToolError(
            code="web_search_invalid_response",
            detail="The public web-search provider returned an invalid response.",
        )
    normalized = [
        result
        for item in results[:max_results]
        if (result := _normalize_result(item)) is not None
    ]
    return WebSearchOutput(
        query=arguments.query,
        results=normalized,
    )


async def _execute_tavily_search(
    *,
    query: str,
    max_results: int,
    api_key: str,
    timeout_seconds: float,
) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        response = await client.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "query": query,
                "max_results": max_results,
                "search_depth": "basic",
                "include_answer": False,
                "include_images": False,
                "include_raw_content": False,
            },
        )
    if response.status_code in {401, 403}:
        raise ToolError(
            code="web_search_authentication_failed",
            detail="The public web-search provider rejected its backend credentials.",
        )
    if response.status_code == 429:
        raise ToolError(
            code="web_search_rate_limited",
            detail="The public web-search provider rate limit was reached.",
        )
    if response.is_error:
        raise ToolError(
            code="web_search_unavailable",
            detail="The public web-search provider is temporarily unavailable.",
        )
    result = response.json()
    if not isinstance(result, dict):
        raise TypeError("Tavily returned a non-object response.")
    return result


def _normalize_result(value: object) -> WebSearchResult | None:
    if not isinstance(value, dict):
        return None
    title = value.get("title")
    url = value.get("url")
    content = value.get("content")
    score = value.get("score")
    if not isinstance(title, str) or not title.strip():
        return None
    if not isinstance(url, str) or not url.startswith(("https://", "http://")):
        return None
    return WebSearchResult(
        title=title.strip()[:300],
        url=url[:2048],
        content=content[:2000] if isinstance(content, str) else "",
        score=float(score) if isinstance(score, int | float) else None,
    )

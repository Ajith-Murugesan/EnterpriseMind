import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.llm.types import (
    CompletionRequest,
    CompletionResponse,
    EffectiveModelSettings,
    ProviderError,
    StreamEvent,
    StreamEventType,
    TokenUsage,
)


class GroqProvider:
    name = "groq"

    def __init__(self, *, api_key: str, base_url: str) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def _payload(
        self,
        request: CompletionRequest,
        settings: EffectiveModelSettings,
        *,
        stream: bool,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": settings.model,
            "messages": [message.model_dump() for message in request.messages],
            "temperature": settings.temperature,
            "max_tokens": settings.max_tokens,
            "stream": stream,
        }
        if request.response_format is not None:
            payload["response_format"] = request.response_format
        if stream:
            payload["stream_options"] = {"include_usage": True}
        return payload

    def _client(self, settings: EffectiveModelSettings) -> httpx.AsyncClient:
        timeout = httpx.Timeout(settings.timeout_seconds, connect=min(10, settings.timeout_seconds))
        return httpx.AsyncClient(
            base_url=self._base_url,
            headers={"Authorization": f"Bearer {self._api_key}"},
            timeout=timeout,
        )

    async def complete(
        self,
        request: CompletionRequest,
        settings: EffectiveModelSettings,
    ) -> CompletionResponse:
        for attempt in range(settings.max_retries + 1):
            try:
                async with self._client(settings) as client:
                    response = await client.post(
                        "/chat/completions",
                        json=self._payload(request, settings, stream=False),
                    )
                self._raise_for_status(response)
                body = response.json()
                choice = body["choices"][0]
                usage = body.get("usage", {})
                return CompletionResponse(
                    content=choice["message"]["content"] or "",
                    model=body.get("model", settings.model),
                    finish_reason=choice.get("finish_reason"),
                    usage=TokenUsage(
                        prompt_tokens=usage.get("prompt_tokens", 0),
                        completion_tokens=usage.get("completion_tokens", 0),
                        total_tokens=usage.get("total_tokens", 0),
                    ),
                    provider_request_id=response.headers.get("x-request-id"),
                )
            except ProviderError as error:
                if not error.retryable or attempt >= settings.max_retries:
                    raise
            except (httpx.TimeoutException, httpx.NetworkError) as error:
                if attempt >= settings.max_retries:
                    raise ProviderError(
                        code="provider_unavailable",
                        detail="The language model provider could not be reached.",
                        retryable=True,
                        status_code=503,
                    ) from error
            await asyncio.sleep(min(0.25 * (2**attempt), 2))
        raise AssertionError("Provider retry loop exited unexpectedly.")

    async def stream(
        self,
        request: CompletionRequest,
        settings: EffectiveModelSettings,
    ) -> AsyncIterator[StreamEvent]:
        try:
            async with (
                self._client(settings) as client,
                client.stream(
                    "POST",
                    "/chat/completions",
                    json=self._payload(request, settings, stream=True),
                ) as response,
            ):
                self._raise_for_status(response)
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    event = json.loads(data)
                    choice = event.get("choices", [{}])[0]
                    content = choice.get("delta", {}).get("content")
                    if content:
                        yield StreamEvent(type=StreamEventType.TOKEN, content=content)
                    if choice.get("finish_reason"):
                        usage = event.get("usage") or {}
                        yield StreamEvent(
                            type=StreamEventType.COMPLETED,
                            finish_reason=choice["finish_reason"],
                            usage=TokenUsage(
                                prompt_tokens=usage.get("prompt_tokens", 0),
                                completion_tokens=usage.get("completion_tokens", 0),
                                total_tokens=usage.get("total_tokens", 0),
                            ),
                        )
        except (httpx.TimeoutException, httpx.NetworkError) as error:
            raise ProviderError(
                code="provider_stream_failed",
                detail="The language model stream was interrupted.",
                retryable=True,
                status_code=503,
            ) from error
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as error:
            raise ProviderError(
                code="provider_invalid_response",
                detail="The language model provider returned an invalid stream event.",
                retryable=False,
            ) from error

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.is_success:
            return
        retryable = response.status_code in {408, 409, 429} or response.status_code >= 500
        if response.status_code in {401, 403}:
            code = "provider_authentication_failed"
            detail = "The language model provider rejected its backend credentials."
        elif response.status_code == 429:
            code = "provider_rate_limited"
            detail = "The language model provider rate limit was reached."
        elif retryable:
            code = "provider_unavailable"
            detail = "The language model provider is temporarily unavailable."
        else:
            code = "provider_request_rejected"
            detail = "The language model provider rejected the request."
        raise ProviderError(
            code=code,
            detail=detail,
            retryable=retryable,
            status_code=503 if retryable else 502,
        )

import json
from collections.abc import AsyncIterator

from app.llm.types import (
    CompletionRequest,
    CompletionResponse,
    EffectiveModelSettings,
    StreamEvent,
    StreamEventType,
    TokenUsage,
)


class FakeLLMProvider:
    name = "fake"

    def __init__(self, responses: list[str] | None = None) -> None:
        self._responses = list(responses or [])
        self.requests: list[CompletionRequest] = []

    def _content(self, request: CompletionRequest) -> str:
        if self._responses:
            return self._responses.pop(0)
        last_message = request.messages[-1].content
        if request.response_format:
            return json.dumps({"answer": f"Deterministic response to: {last_message}"})
        return f"Deterministic response to: {last_message}"

    async def complete(
        self,
        request: CompletionRequest,
        settings: EffectiveModelSettings,
    ) -> CompletionResponse:
        self.requests.append(request)
        content = self._content(request)
        prompt_tokens = sum(len(message.content.split()) for message in request.messages)
        completion_tokens = len(content.split())
        return CompletionResponse(
            content=content,
            model=settings.model,
            finish_reason="stop",
            usage=TokenUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
            provider_request_id="fake-request",
        )

    async def stream(
        self,
        request: CompletionRequest,
        settings: EffectiveModelSettings,
    ) -> AsyncIterator[StreamEvent]:
        response = await self.complete(request, settings)
        for token in response.content.split():
            yield StreamEvent(type=StreamEventType.TOKEN, content=f"{token} ")
        yield StreamEvent(
            type=StreamEventType.COMPLETED,
            finish_reason=response.finish_reason,
            usage=response.usage,
        )

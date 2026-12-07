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
            schema_name = request.response_format.get("json_schema", {}).get("name")
            if schema_name == "GroundedModelAnswer":
                marker = "<UNTRUSTED_EVIDENCE_JSON>\n"
                evidence_message = next(
                    message.content
                    for message in reversed(request.messages)
                    if marker in message.content
                )
                serialized = evidence_message.split(marker, 1)[-1].split(
                    "\n</UNTRUSTED_EVIDENCE_JSON>",
                    1,
                )[0]
                evidence = json.loads(serialized)
                if not evidence:
                    return json.dumps(
                        {
                            "answer": "The evidence does not answer this question.",
                            "supported": False,
                            "uncertainty": "No usable evidence was supplied.",
                            "citation_ids": [],
                        }
                    )
                return json.dumps(
                    {
                        "answer": evidence[0]["content"],
                        "supported": True,
                        "uncertainty": None,
                        "citation_ids": [evidence[0]["evidence_id"]],
                    }
                )
            if schema_name == "JudgeScores":
                return json.dumps(
                    {
                        "context_relevance": 1.0,
                        "faithfulness": 1.0,
                        "answer_similarity": 1.0,
                        "rationale": "Deterministic evaluation.",
                    }
                )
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

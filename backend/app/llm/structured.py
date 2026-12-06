import json
import logging

from pydantic import BaseModel, ValidationError

from app.llm.types import (
    ChatMessage,
    CompletionRequest,
    EffectiveModelSettings,
    LLMProvider,
    MessageRole,
    ProviderError,
)

logger = logging.getLogger(__name__)


async def complete_structured[StructuredModel: BaseModel](
    *,
    provider: LLMProvider,
    request: CompletionRequest,
    settings: EffectiveModelSettings,
    response_model: type[StructuredModel],
    repair_attempts: int,
) -> StructuredModel:
    current_request = request.model_copy(
        update={
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": response_model.__name__,
                    "schema": response_model.model_json_schema(),
                },
            }
        }
    )
    for attempt in range(repair_attempts + 1):
        response = await provider.complete(current_request, settings)
        try:
            return response_model.model_validate_json(response.content)
        except (ValidationError, json.JSONDecodeError) as error:
            logger.warning(
                "structured_output_validation_failed",
                extra={"attempt": attempt + 1, "model": settings.model},
            )
            if attempt >= repair_attempts:
                raise ProviderError(
                    code="structured_output_invalid",
                    detail="The model response did not match the required output schema.",
                    retryable=False,
                    status_code=502,
                ) from error
            current_request = CompletionRequest(
                messages=[
                    *current_request.messages,
                    ChatMessage(role=MessageRole.ASSISTANT, content=response.content),
                    ChatMessage(
                        role=MessageRole.USER,
                        content=(
                            "Return only valid JSON matching this schema: "
                            f"{json.dumps(response_model.model_json_schema())}"
                        ),
                    ),
                ],
                model=current_request.model,
                temperature=0,
                max_tokens=current_request.max_tokens,
                response_format=current_request.response_format,
            )
    raise AssertionError("Structured output loop exited unexpectedly.")

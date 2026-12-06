from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.dependencies import CurrentUser, DatabaseSession, require_permission
from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.db.models import PromptVersion, User
from app.llm.types import ChatMessage, CompletionRequest, MessageRole, ProviderError
from app.schemas.llm import (
    CompletionExecutionRequest,
    CompletionExecutionResponse,
    ModelConfigurationResponse,
    ModelConfigurationUpdate,
    PromptRenderRequest,
    PromptRenderResponse,
    PromptVersionCreate,
    PromptVersionResponse,
)
from app.services.llm import (
    execute_completion,
    get_active_model_configuration,
    replace_model_configuration,
)
from app.services.prompts import (
    activate_prompt_version,
    create_prompt_version,
    get_prompt_version,
    render_prompt,
)

router = APIRouter()
type AdminUser = Annotated[User, Depends(require_permission(PermissionCode.ADMIN_MANAGE))]


@router.get("/config", response_model=ModelConfigurationResponse)
async def read_model_configuration(
    session: DatabaseSession,
    _: AdminUser,
) -> ModelConfigurationResponse:
    return ModelConfigurationResponse.model_validate(await get_active_model_configuration(session))


@router.put("/config", response_model=ModelConfigurationResponse)
async def update_model_configuration(
    payload: ModelConfigurationUpdate,
    session: DatabaseSession,
    user: AdminUser,
) -> ModelConfigurationResponse:
    configuration = await replace_model_configuration(
        session,
        payload=payload,
        created_by_id=user.id,
    )
    return ModelConfigurationResponse.model_validate(configuration)


@router.get("/prompts", response_model=list[PromptVersionResponse])
async def list_prompt_versions(
    session: DatabaseSession,
    _: AdminUser,
    name: str | None = Query(default=None),
    environment: str | None = Query(default=None),
) -> list[PromptVersionResponse]:
    query = select(PromptVersion).order_by(
        PromptVersion.name,
        PromptVersion.environment,
        PromptVersion.version.desc(),
    )
    if name:
        query = query.where(PromptVersion.name == name)
    if environment:
        query = query.where(PromptVersion.environment == environment)
    prompts = (await session.scalars(query)).all()
    return [PromptVersionResponse.model_validate(prompt) for prompt in prompts]


@router.post(
    "/prompts/{name}/versions",
    response_model=PromptVersionResponse,
    status_code=201,
)
async def add_prompt_version(
    name: str,
    payload: PromptVersionCreate,
    session: DatabaseSession,
    user: AdminUser,
) -> PromptVersionResponse:
    prompt = await create_prompt_version(
        session,
        name=name,
        payload=payload,
        created_by_id=user.id,
    )
    return PromptVersionResponse.model_validate(prompt)


@router.post(
    "/prompts/{name}/versions/{version}/activate",
    response_model=PromptVersionResponse,
)
async def activate_prompt(
    name: str,
    version: int,
    session: DatabaseSession,
    _: AdminUser,
    environment: str = Query(default="development"),
) -> PromptVersionResponse:
    prompt = await get_prompt_version(
        session,
        name=name,
        environment=environment,
        version=version,
    )
    await activate_prompt_version(session, prompt)
    await session.commit()
    await session.refresh(prompt)
    return PromptVersionResponse.model_validate(prompt)


@router.post("/prompts/{name}/render", response_model=PromptRenderResponse)
async def preview_prompt(
    name: str,
    payload: PromptRenderRequest,
    session: DatabaseSession,
    _: AdminUser,
) -> PromptRenderResponse:
    prompt = await get_prompt_version(
        session,
        name=name,
        environment=payload.environment,
    )
    return PromptRenderResponse(
        name=prompt.name,
        version=prompt.version,
        environment=prompt.environment,
        content=render_prompt(prompt, payload.variables),
    )


@router.post("/completions", response_model=CompletionExecutionResponse)
async def complete(
    payload: CompletionExecutionRequest,
    session: DatabaseSession,
    user: CurrentUser,
) -> CompletionExecutionResponse:
    messages = list(payload.messages)
    prompt_version: int | None = None
    if payload.prompt_name:
        prompt = await get_prompt_version(
            session,
            name=payload.prompt_name,
            environment=payload.prompt_environment,
            version=payload.prompt_version,
        )
        prompt_version = prompt.version
        messages.insert(
            0,
            ChatMessage(
                role=MessageRole.SYSTEM,
                content=render_prompt(prompt, payload.prompt_variables),
            ),
        )
    request = CompletionRequest(
        messages=messages,
        model=payload.model,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
    )
    try:
        trace, response = await execute_completion(
            session,
            request=request,
            user_id=user.id,
            prompt_name=payload.prompt_name,
            prompt_version=prompt_version,
        )
    except ProviderError as error:
        raise AppError(
            status_code=error.status_code,
            code=error.code,
            title="Language model request failed",
            detail=error.detail,
        ) from error
    return CompletionExecutionResponse(trace_id=trace.id, completion=response)

import logging
from datetime import UTC, datetime
from typing import Any

from langchain_core.prompts import PromptTemplate
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import PromptVersion
from app.schemas.llm import PromptVersionCreate

logger = logging.getLogger(__name__)


def template_variables(template: str) -> set[str]:
    try:
        prompt = PromptTemplate.from_template(
            template,
            template_format="f-string",
            validate_template=True,
        )
    except ValueError as error:
        raise AppError(
            status_code=422,
            code="prompt_template_invalid",
            title="Prompt template is invalid",
            detail="The prompt template contains invalid braces or placeholders.",
        ) from error
    return set(prompt.input_variables)


async def create_prompt_version(
    session: AsyncSession,
    *,
    name: str,
    payload: PromptVersionCreate,
    created_by_id: str | None,
) -> PromptVersion:
    declared = set(payload.required_variables)
    discovered = template_variables(payload.template)
    if declared != discovered:
        raise AppError(
            status_code=422,
            code="prompt_variables_mismatch",
            title="Prompt variables do not match",
            detail=("required_variables must exactly match the placeholders used by the template."),
        )

    latest = await session.scalar(
        select(func.max(PromptVersion.version)).where(
            PromptVersion.name == name,
            PromptVersion.environment == payload.environment,
        )
    )
    prompt = PromptVersion(
        name=name,
        environment=payload.environment,
        version=(latest or 0) + 1,
        template=payload.template,
        required_variables=sorted(declared),
        is_active=False,
        created_by_id=created_by_id,
        created_at=datetime.now(UTC),
    )
    session.add(prompt)
    await session.flush()
    if payload.activate:
        await activate_prompt_version(session, prompt)
    await session.commit()
    await session.refresh(prompt)
    logger.info(
        "prompt_version_created",
        extra={"prompt_name": name, "version": prompt.version},
    )
    return prompt


async def activate_prompt_version(
    session: AsyncSession,
    prompt: PromptVersion,
) -> PromptVersion:
    await session.execute(
        update(PromptVersion)
        .where(
            PromptVersion.name == prompt.name,
            PromptVersion.environment == prompt.environment,
            PromptVersion.id != prompt.id,
        )
        .values(is_active=False)
    )
    prompt.is_active = True
    await session.flush()
    logger.info(
        "prompt_version_activated",
        extra={"prompt_name": prompt.name, "version": prompt.version},
    )
    return prompt


async def get_prompt_version(
    session: AsyncSession,
    *,
    name: str,
    environment: str,
    version: int | None = None,
) -> PromptVersion:
    query = select(PromptVersion).where(
        PromptVersion.name == name,
        PromptVersion.environment == environment,
    )
    if version is None:
        query = query.where(PromptVersion.is_active.is_(True))
    else:
        query = query.where(PromptVersion.version == version)
    prompt = await session.scalar(query)
    if prompt is None:
        raise AppError(
            status_code=404,
            code="prompt_not_found",
            title="Prompt was not found",
            detail="The requested prompt version does not exist in this environment.",
        )
    return prompt


def render_prompt(prompt: PromptVersion, variables: dict[str, Any]) -> str:
    required = set(prompt.required_variables)
    missing = required - variables.keys()
    if missing:
        raise AppError(
            status_code=422,
            code="prompt_variables_missing",
            title="Prompt variables are missing",
            detail=f"Missing required prompt variables: {', '.join(sorted(missing))}.",
        )
    safe_values = {key: str(variables[key]) for key in required}
    try:
        template = PromptTemplate.from_template(
            prompt.template,
            template_format="f-string",
            validate_template=True,
        )
        return template.format(**safe_values)
    except (KeyError, ValueError) as error:
        raise AppError(
            status_code=422,
            code="prompt_render_failed",
            title="Prompt could not be rendered",
            detail="The prompt template could not be rendered with the supplied variables.",
        ) from error

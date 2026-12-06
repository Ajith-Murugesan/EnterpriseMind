import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.db.models import PromptVersion
from app.schemas.llm import PromptVersionCreate
from app.services.prompts import (
    activate_prompt_version,
    create_prompt_version,
    get_prompt_version,
    render_prompt,
)


async def test_prompt_versions_are_immutable_and_activation_rolls_back(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        first = await create_prompt_version(
            session,
            name="chat",
            payload=PromptVersionCreate(
                template="Answer: {question}",
                required_variables=["question"],
                activate=True,
            ),
            created_by_id=None,
        )
        second = await create_prompt_version(
            session,
            name="chat",
            payload=PromptVersionCreate(
                template="New answer: {question}",
                required_variables=["question"],
                activate=True,
            ),
            created_by_id=None,
        )

        assert first.version == 1
        assert second.version == 2
        active = await get_prompt_version(
            session,
            name="chat",
            environment="development",
        )
        assert active.id == second.id

        await activate_prompt_version(session, first)
        await session.commit()
        active = await get_prompt_version(
            session,
            name="chat",
            environment="development",
        )
        assert active.id == first.id
        versions = (
            await session.scalars(select(PromptVersion).where(PromptVersion.name == "chat"))
        ).all()
        assert len(versions) == 2


async def test_prompt_rendering_requires_declared_variables(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        prompt = await create_prompt_version(
            session,
            name="rag",
            payload=PromptVersionCreate(
                template="Context: {context}\nQuestion: {question}",
                required_variables=["context", "question"],
                activate=True,
            ),
            created_by_id=None,
        )

        assert (
            render_prompt(
                prompt,
                {"context": "Approved policy", "question": "What changed?"},
            )
            == "Context: Approved policy\nQuestion: What changed?"
        )

        with pytest.raises(AppError) as error:
            render_prompt(prompt, {"context": "Approved policy"})
        assert error.value.code == "prompt_variables_missing"


async def test_prompt_creation_rejects_variable_mismatch(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        with pytest.raises(AppError) as error:
            await create_prompt_version(
                session,
                name="report",
                payload=PromptVersionCreate(
                    template="Report: {findings}",
                    required_variables=[],
                ),
                created_by_id=None,
            )

        assert error.value.code == "prompt_variables_mismatch"

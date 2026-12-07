from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.dependencies import DatabaseSession, require_permission
from app.core.permissions import PermissionCode
from app.db.models import User
from app.schemas.agents import (
    AgentExecutionListResponse,
    AgentExecutionResponse,
    AgentExecutionStart,
    AgentExecutionStatus,
)
from app.services.agents import (
    cancel_agent_execution,
    create_agent_execution,
    get_agent_execution,
    list_agent_executions,
    prepare_agent_resume,
    run_agent_execution,
)

router = APIRouter()
AgentUser = Annotated[
    User,
    Depends(require_permission(PermissionCode.AGENT_EXECUTE)),
]


@router.post(
    "/executions",
    response_model=AgentExecutionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def start_execution(
    payload: AgentExecutionStart,
    background_tasks: BackgroundTasks,
    session: DatabaseSession,
    user: AgentUser,
) -> AgentExecutionResponse:
    execution = await create_agent_execution(session, user=user, payload=payload)
    session_factory = async_sessionmaker(session.bind, expire_on_commit=False)
    background_tasks.add_task(run_agent_execution, session_factory, execution.id)
    return await get_agent_execution(session, execution_id=execution.id, user=user)


@router.get("/executions", response_model=AgentExecutionListResponse)
async def execution_list(
    session: DatabaseSession,
    user: AgentUser,
    execution_status: Annotated[
        AgentExecutionStatus | None,
        Query(alias="status"),
    ] = None,
    workflow_type: Annotated[str | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AgentExecutionListResponse:
    return await list_agent_executions(
        session,
        user=user,
        status=execution_status,
        workflow_type=workflow_type,
        limit=limit,
    )


@router.get("/executions/{execution_id}", response_model=AgentExecutionResponse)
async def execution_detail(
    execution_id: str,
    session: DatabaseSession,
    user: AgentUser,
) -> AgentExecutionResponse:
    return await get_agent_execution(session, execution_id=execution_id, user=user)


@router.post("/executions/{execution_id}/cancel", response_model=AgentExecutionResponse)
async def cancel_execution(
    execution_id: str,
    session: DatabaseSession,
    user: AgentUser,
) -> AgentExecutionResponse:
    return await cancel_agent_execution(
        session,
        execution_id=execution_id,
        user=user,
    )


@router.post("/executions/{execution_id}/resume", response_model=AgentExecutionResponse)
async def resume_execution(
    execution_id: str,
    background_tasks: BackgroundTasks,
    session: DatabaseSession,
    user: AgentUser,
) -> AgentExecutionResponse:
    await prepare_agent_resume(session, execution_id=execution_id, user=user)
    session_factory = async_sessionmaker(session.bind, expire_on_commit=False)
    background_tasks.add_task(run_agent_execution, session_factory, execution_id)
    return await get_agent_execution(session, execution_id=execution_id, user=user)

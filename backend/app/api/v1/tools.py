from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.dependencies import DatabaseSession, require_permission
from app.core.config import get_settings
from app.core.permissions import PermissionCode
from app.db.models import ToolExecution, User
from app.schemas.approvals import ApprovalDecisionRequest
from app.schemas.tools import (
    ToolDefinitionResponse,
    ToolExecutionListResponse,
    ToolExecutionResponse,
    ToolInvocationRequest,
)
from app.services.tools import (
    _execution_response,
    invoke_tool,
    list_tool_executions,
)
from app.tools.registry import get_tool_registry

router = APIRouter()
ToolUser = Annotated[
    User,
    Depends(require_permission(PermissionCode.TOOL_EXECUTE)),
]
ApprovalReviewer = Annotated[
    User,
    Depends(require_permission(PermissionCode.APPROVAL_REVIEW)),
]


@router.get("", response_model=list[ToolDefinitionResponse])
async def list_tools(user: ToolUser) -> list[ToolDefinitionResponse]:
    permissions = {item.code for item in user.role.permissions}
    return [
        ToolDefinitionResponse(
            name=definition.name,
            description=definition.description,
            version=definition.version,
            input_schema=definition.input_model.model_json_schema(),
            output_schema=definition.output_model.model_json_schema(),
            permissions=sorted(item.value for item in definition.permissions),
            side_effect=definition.side_effect,
            timeout_seconds=definition.timeout_seconds,
            approval_policy=definition.approval_policy,
        )
        for definition in get_tool_registry().available_for(permissions)
    ]


@router.post("/{tool_name}/execute", response_model=ToolExecutionResponse)
async def execute_tool(
    tool_name: str,
    payload: ToolInvocationRequest,
    session: DatabaseSession,
    user: ToolUser,
) -> ToolExecutionResponse:
    settings = get_settings()
    return await invoke_tool(
        session,
        registry=get_tool_registry(),
        tool_name=tool_name,
        raw_arguments=payload.arguments,
        user=user,
        idempotency_key=payload.idempotency_key,
        workflow_id=payload.workflow_id,
        conversation_id=payload.conversation_id,
        remaining_tool_calls=(
            payload.remaining_tool_calls
            if payload.remaining_tool_calls is not None
            else settings.tool_max_calls_per_workflow
        ),
        recursion_depth=payload.recursion_depth,
    )


@router.post(
    "/executions/{execution_id}/resume",
    response_model=ToolExecutionResponse,
)
async def resume_execution(
    execution_id: str,
    background_tasks: BackgroundTasks,
    session: DatabaseSession,
    reviewer: ApprovalReviewer,
) -> ToolExecutionResponse:
    from app.services.agents import (
        prepare_agent_approval_resume,
        run_agent_execution,
    )
    from app.services.approvals import (
        decide_approval,
        pending_approval_for_tool,
    )

    approval = await pending_approval_for_tool(
        session,
        execution_id=execution_id,
    )
    result = await decide_approval(
        session,
        approval_id=approval.id,
        reviewer=reviewer,
        decision=ApprovalDecisionRequest(expected_version=approval.version),
        approve=True,
    )
    if result.workflow_action == "resume" and result.approval.workflow_id is not None:
        await prepare_agent_approval_resume(
            session,
            execution_id=result.approval.workflow_id,
        )
        factory = async_sessionmaker(session.bind, expire_on_commit=False)
        background_tasks.add_task(
            run_agent_execution,
            factory,
            result.approval.workflow_id,
        )
    execution = await session.get(ToolExecution, execution_id)
    if execution is None:
        raise RuntimeError("The approved tool execution was not found.")
    return _execution_response(execution, result=execution.sanitized_result)


@router.get("/executions/history", response_model=ToolExecutionListResponse)
async def execution_history(
    session: DatabaseSession,
    user: ToolUser,
    workflow_id: str | None = Query(default=None, max_length=36),
    limit: int = Query(default=50, ge=1, le=200),
) -> ToolExecutionListResponse:
    records, total = await list_tool_executions(
        session,
        user=user,
        workflow_id=workflow_id,
        limit=limit,
    )
    return ToolExecutionListResponse(
        items=[
            _execution_response(record, result=record.sanitized_result)
            for record in records
        ],
        total=total,
    )

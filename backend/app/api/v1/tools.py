from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import DatabaseSession, require_permission
from app.core.config import get_settings
from app.core.permissions import PermissionCode
from app.db.models import User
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
    resume_tool_execution,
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
    session: DatabaseSession,
    reviewer: ApprovalReviewer,
) -> ToolExecutionResponse:
    return await resume_tool_execution(
        session,
        registry=get_tool_registry(),
        execution_id=execution_id,
        reviewer=reviewer,
    )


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

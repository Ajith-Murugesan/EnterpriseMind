import asyncio
import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.context import current_trace_id, observability_context
from app.core.errors import AppError
from app.core.metrics import WORKFLOW_RUNS
from app.core.permissions import PermissionCode
from app.db.models import AgentCheckpoint, AgentExecution, Conversation, ToolExecution, User
from app.schemas.agents import (
    TERMINAL_AGENT_STATUSES,
    AgentCheckpointResponse,
    AgentExecutionListResponse,
    AgentExecutionResponse,
    AgentExecutionStart,
    AgentExecutionStatus,
    AgentExecutionSummary,
    AgentPlan,
    AgentWorkflowState,
)
from app.schemas.rag import RagOutcome, RagQueryRequest
from app.services.guardrails import enforce_input
from app.services.memory import get_memory_repository
from app.services.rag import execute_grounded_query
from app.services.tools import invoke_tool, redact_payload
from app.tools.registry import get_tool_registry
from app.tools.types import ToolExecutionStatus

logger = logging.getLogger(__name__)
ORDER_ID_PATTERN = re.compile(r"\bORD-[0-9]{4}\b", re.IGNORECASE)
CUSTOMER_ID_PATTERN = re.compile(r"\bCUS-[0-9]{4}\b", re.IGNORECASE)
SPECIALIST_NODES = {"operations", "knowledge", "research", "analysis", "report", "final"}
TRANSITIONS: dict[AgentExecutionStatus, set[AgentExecutionStatus]] = {
    AgentExecutionStatus.STARTING: {
        AgentExecutionStatus.RUNNING,
        AgentExecutionStatus.CANCELLED,
        AgentExecutionStatus.FAILED,
    },
    AgentExecutionStatus.RUNNING: {
        AgentExecutionStatus.WAITING_APPROVAL,
        AgentExecutionStatus.COMPLETED,
        AgentExecutionStatus.FAILED,
        AgentExecutionStatus.CANCELLED,
        AgentExecutionStatus.TIMED_OUT,
    },
    AgentExecutionStatus.WAITING_APPROVAL: {
        AgentExecutionStatus.STARTING,
        AgentExecutionStatus.RUNNING,
        AgentExecutionStatus.CANCELLED,
        AgentExecutionStatus.FAILED,
    },
    AgentExecutionStatus.FAILED: {AgentExecutionStatus.STARTING},
    AgentExecutionStatus.TIMED_OUT: {AgentExecutionStatus.STARTING},
    AgentExecutionStatus.COMPLETED: set(),
    AgentExecutionStatus.CANCELLED: set(),
}

class GraphState(TypedDict):
    workflow: dict[str, Any]
    next_node: str


class WorkflowCancelled(Exception):
    pass


class WorkflowApprovalRequired(Exception):
    pass


async def create_agent_execution(
    session: AsyncSession,
    *,
    user: User,
    payload: AgentExecutionStart,
) -> AgentExecution:
    guarded_request = await enforce_input(
        session,
        boundary="agent_input",
        content=payload.request,
        user_id=user.id,
        metadata={"workflow_type": payload.workflow_type},
    )
    if payload.conversation_id is not None:
        conversation = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == user.id,
                Conversation.deleted_at.is_(None),
            )
        )
        if conversation is None:
            raise AppError(
                status_code=404,
                code="conversation_not_found",
                title="Conversation was not found",
                detail="The workflow conversation does not exist or is not owned by the caller.",
            )
    now = datetime.now(UTC)
    execution_id = str(uuid.uuid4())
    state = AgentWorkflowState(
        execution_id=execution_id,
        request=guarded_request,
        requester_user_id=user.id,
        conversation_id=payload.conversation_id,
    )
    execution = AgentExecution(
        id=execution_id,
        trace_id=current_trace_id(),
        display_id=f"RUN-{uuid.uuid4().hex[:8].upper()}",
        requester_user_id=user.id,
        conversation_id=payload.conversation_id,
        workflow_type=payload.workflow_type,
        request_text=guarded_request,
        priority=payload.priority,
        intent=None,
        route=[],
        route_reason=None,
        status=AgentExecutionStatus.STARTING,
        current_node=None,
        state_version=state.schema_version,
        state=state.model_dump(mode="json"),
        final_output=None,
        error_code=None,
        error_detail=None,
        cancel_requested=False,
        created_at=now,
        started_at=None,
        updated_at=now,
        completed_at=None,
    )
    session.add(execution)
    await session.commit()
    await session.refresh(execution)
    return execution


async def run_agent_execution(
    session_factory: async_sessionmaker[AsyncSession],
    execution_id: str,
) -> None:
    async with session_factory() as session:
        execution = await session.get(AgentExecution, execution_id)
        if execution is None or AgentExecutionStatus(execution.status) in TERMINAL_AGENT_STATUSES:
            return
        user = (
            await session.get(User, execution.requester_user_id)
            if execution.requester_user_id is not None
            else None
        )
        if user is None:
            await _fail_execution(
                session,
                execution,
                code="workflow_requester_unavailable",
                detail="The workflow requester is no longer available.",
            )
            return
        if execution.cancel_requested:
            await _finish_cancelled(session, execution)
            return

        _transition(execution, AgentExecutionStatus.RUNNING)
        execution.started_at = execution.started_at or datetime.now(UTC)
        execution.updated_at = datetime.now(UTC)
        await session.commit()

        state = AgentWorkflowState.model_validate(execution.state)
        graph = _build_graph(session=session, execution=execution, user=user)
        settings = get_settings()
        try:
            with observability_context(trace_id=execution.trace_id):
                result = await _invoke_graph_with_timeout(
                    graph,
                    state=state,
                    settings=settings,
                )
            completed_state = AgentWorkflowState.model_validate(result["workflow"])
            execution = await session.get(AgentExecution, execution_id)
            if execution is None:
                return
            _transition(execution, AgentExecutionStatus.COMPLETED)
            execution.current_node = "final"
            execution.state = completed_state.model_dump(mode="json")
            execution.final_output = redact_payload(
                {
                    "response": completed_state.final_response,
                    "outputs": completed_state.outputs,
                    "evidence": completed_state.evidence,
                }
            )
            execution.updated_at = datetime.now(UTC)
            execution.completed_at = execution.updated_at
            await session.commit()
            WORKFLOW_RUNS.labels(
                workflow_type=execution.workflow_type,
                status=AgentExecutionStatus.COMPLETED,
            ).inc()
        except WorkflowCancelled:
            await session.rollback()
            execution = await session.get(AgentExecution, execution_id)
            if execution is not None:
                await _finish_cancelled(session, execution)
        except WorkflowApprovalRequired:
            return
        except TimeoutError:
            await session.rollback()
            execution = await session.get(AgentExecution, execution_id)
            if execution is not None:
                await _finish_with_error(
                    session,
                    execution,
                    status=AgentExecutionStatus.TIMED_OUT,
                    code="workflow_timeout",
                    detail="The workflow exceeded its configured timeout.",
                )
        except Exception:
            await session.rollback()
            logger.exception("agent_workflow_failed", extra={"execution_id": execution_id})
            execution = await session.get(AgentExecution, execution_id)
            if execution is not None:
                await _finish_with_error(
                    session,
                    execution,
                    status=AgentExecutionStatus.FAILED,
                    code="workflow_execution_failed",
                    detail="The workflow failed unexpectedly.",
                )


def _build_graph(
    *,
    session: AsyncSession,
    execution: AgentExecution,
    user: User,
):
    builder = StateGraph(GraphState)

    async def supervisor(state: GraphState) -> GraphState:
        await _ensure_active(session, execution.id)
        workflow = AgentWorkflowState.model_validate(state["workflow"])
        if workflow.plan is None:
            plan = classify_workflow(
                workflow.request,
                workflow_type=execution.workflow_type,
            )
            _validate_plan(plan, user)
            workflow.plan = plan
            workflow.intent = plan.intent
            workflow.cursor = 0
        next_node = workflow.plan.route[workflow.cursor]
        await _checkpoint(
            session,
            execution_id=execution.id,
            node="supervisor",
            workflow=workflow,
            output=workflow.plan.model_dump(mode="json"),
        )
        return {"workflow": workflow.model_dump(mode="json"), "next_node": next_node}

    async def operations(state: GraphState) -> GraphState:
        workflow = AgentWorkflowState.model_validate(state["workflow"])
        await _ensure_active(session, execution.id)
        order_match = ORDER_ID_PATTERN.search(workflow.request)
        output: dict[str, object] = {}
        if order_match is None:
            output["order"] = {
                "status": "missing",
                "detail": "No order identifier was provided.",
            }
        else:
            result = await invoke_tool(
                session,
                registry=get_tool_registry(),
                tool_name="get_order_status",
                raw_arguments={"order_id": order_match.group(0).upper()},
                user=user,
                idempotency_key=f"{execution.id}:order:{order_match.group(0).upper()}",
                workflow_id=execution.id,
                conversation_id=execution.conversation_id,
                remaining_tool_calls=(
                    get_settings().tool_max_calls_per_workflow - workflow.tool_calls
                ),
                recursion_depth=0,
            )
            workflow.tool_calls += 1
            order_output = result.model_dump(mode="json")
            output["order"] = order_output
            workflow.tool_results.append(
                {
                    "tool": "get_order_status",
                    "execution_id": result.id,
                    **order_output,
                }
            )
        if "ticket" in workflow.request.casefold():
            customer_match = CUSTOMER_ID_PATTERN.search(workflow.request)
            if customer_match is None:
                output["ticket"] = {
                    "status": "missing",
                    "detail": "No customer identifier was provided.",
                }
            else:
                priority = (
                    "HIGH"
                    if execution.priority == "high"
                    or any(
                        term in workflow.request.casefold()
                        for term in ("high priority", "urgent")
                    )
                    else "NORMAL"
                )
                ticket_result = await invoke_tool(
                    session,
                    registry=get_tool_registry(),
                    tool_name="create_support_ticket",
                    raw_arguments={
                        "issue": workflow.request,
                        "priority": priority,
                        "customer_id": customer_match.group(0).upper(),
                    },
                    user=user,
                    idempotency_key=f"{execution.id}:support-ticket",
                    workflow_id=execution.id,
                    conversation_id=execution.conversation_id,
                    remaining_tool_calls=(
                        get_settings().tool_max_calls_per_workflow
                        - workflow.tool_calls
                    ),
                    recursion_depth=0,
                )
                workflow.tool_calls += 1
                ticket_output = ticket_result.model_dump(mode="json")
                output["ticket"] = ticket_output
                workflow.tool_results.append(
                    {
                        "tool": "create_support_ticket",
                        "execution_id": ticket_result.id,
                        **ticket_output,
                    }
                )
                if ticket_result.status == ToolExecutionStatus.AWAITING_APPROVAL:
                    workflow.outputs["operations"] = output
                    workflow.approval = {
                        "tool_execution_id": ticket_result.id,
                        "status": "pending",
                    }
                    workflow.status = AgentExecutionStatus.WAITING_APPROVAL
                    workflow.cursor += 1
                    await _checkpoint(
                        session,
                        execution_id=execution.id,
                        node="operations",
                        workflow=workflow,
                        output=output,
                        status="waiting_approval",
                    )
                    pending_execution = await session.get(AgentExecution, execution.id)
                    assert pending_execution is not None
                    _transition(
                        pending_execution,
                        AgentExecutionStatus.WAITING_APPROVAL,
                    )
                    pending_execution.updated_at = datetime.now(UTC)
                    await session.commit()
                    raise WorkflowApprovalRequired
        workflow.outputs["operations"] = output
        return await _complete_node(session, execution.id, workflow, "operations", output)

    async def knowledge(state: GraphState) -> GraphState:
        workflow = AgentWorkflowState.model_validate(state["workflow"])
        await _ensure_active(session, execution.id)
        response = None
        for attempt in range(get_settings().agent_transient_retries + 1):
            response = await execute_grounded_query(
                session,
                user=user,
                request=RagQueryRequest(
                    question=(
                        "What company policy applies to this request? "
                        f"{workflow.request}"
                    )
                ),
            )
            workflow.model_calls += 1
            if (
                response.outcome != RagOutcome.RETRIEVAL_FAILED
                or attempt >= get_settings().agent_transient_retries
            ):
                break
            await asyncio.sleep(0.05 * (attempt + 1))
        assert response is not None
        output = response.model_dump(mode="json")
        workflow.outputs["knowledge"] = output
        workflow.evidence.extend(
            [
                {
                    "type": "document",
                    "evidence_id": item.evidence_id,
                    "document_id": item.document_id,
                    "filename": item.filename,
                    "score": item.score,
                    "excerpt": item.excerpt,
                }
                for item in response.evidence
            ]
        )
        return await _complete_node(session, execution.id, workflow, "knowledge", output)

    async def research(state: GraphState) -> GraphState:
        workflow = AgentWorkflowState.model_validate(state["workflow"])
        await _ensure_active(session, execution.id)
        result = await invoke_tool(
            session,
            registry=get_tool_registry(),
            tool_name="web_search",
            raw_arguments={
                "query": workflow.request,
                "max_results": get_settings().tavily_max_results,
            },
            user=user,
            idempotency_key=f"{execution.id}:web-search",
            workflow_id=execution.id,
            conversation_id=execution.conversation_id,
            remaining_tool_calls=(
                get_settings().tool_max_calls_per_workflow - workflow.tool_calls
            ),
            recursion_depth=0,
        )
        workflow.tool_calls += 1
        tool_output = result.model_dump(mode="json")
        workflow.tool_results.append(
            {
                "tool": "web_search",
                "execution_id": result.id,
                **tool_output,
            }
        )
        sources = result.result.get("results", []) if result.result else []
        output = {
            "sources": sources,
            "source_policy": "public_web_untrusted",
            "tool_execution_id": result.id,
            "status": result.status,
            "error_code": result.error_code,
        }
        workflow.outputs["research"] = output
        workflow.evidence.extend(
            [{"type": "public_web", **item} for item in sources]
        )
        return await _complete_node(session, execution.id, workflow, "research", output)

    async def analysis(state: GraphState) -> GraphState:
        workflow = AgentWorkflowState.model_validate(state["workflow"])
        await _ensure_active(session, execution.id)
        operations = workflow.outputs.get("operations")
        knowledge_output = workflow.outputs.get("knowledge")
        research_output = workflow.outputs.get("research")
        missing: list[str] = []
        if "operations" in workflow.plan.route and (
            not isinstance(operations, dict)
            or operations.get("status") in {"missing", "failed", "blocked"}
        ):
            missing.append("verified order data")
        if "knowledge" in workflow.plan.route and (
            not isinstance(knowledge_output, dict)
            or knowledge_output.get("outcome") != RagOutcome.ANSWERED
        ):
            missing.append("applicable policy evidence")
        if "research" in workflow.plan.route and (
            not isinstance(research_output, dict)
            or research_output.get("status") != ToolExecutionStatus.COMPLETED
            or not research_output.get("sources")
        ):
            missing.append("public web evidence")
        output = {
            "consistent": not missing,
            "missing_information": missing,
            "inconsistencies": [],
            "recommendation_confidence": "high" if not missing else "limited",
        }
        workflow.outputs["analysis"] = output
        return await _complete_node(session, execution.id, workflow, "analysis", output)

    async def report(state: GraphState) -> GraphState:
        workflow = AgentWorkflowState.model_validate(state["workflow"])
        await _ensure_active(session, execution.id)
        analysis_output = workflow.outputs.get("analysis", {})
        missing = (
            analysis_output.get("missing_information", [])
            if isinstance(analysis_output, dict)
            else []
        )
        order_result = workflow.outputs.get("operations")
        if missing:
            recommendation = "Escalate for human review because required evidence is incomplete."
        elif workflow.intent == "controlled_research":
            recommendation = "Use the cited public web sources to prepare the research summary."
        else:
            recommendation = (
                "Use the verified order facts and cited policy to prepare the customer resolution."
            )
        output = {
            "title": "Customer complaint investigation"
            if workflow.intent == "complaint_investigation"
            else "Enterprise workflow report",
            "request": workflow.request,
            "order_facts": order_result,
            "policy": workflow.outputs.get("knowledge"),
            "public_research": workflow.outputs.get("research"),
            "analysis": analysis_output,
            "recommendation": recommendation,
            "evidence_count": len(workflow.evidence),
        }
        workflow.outputs["report"] = output
        return await _complete_node(session, execution.id, workflow, "report", output)

    async def final(state: GraphState) -> GraphState:
        workflow = AgentWorkflowState.model_validate(state["workflow"])
        await _ensure_active(session, execution.id)
        report_output = workflow.outputs.get("report")
        operations_output = workflow.outputs.get("operations")
        knowledge_output = workflow.outputs.get("knowledge")
        if isinstance(report_output, dict):
            workflow.final_response = str(report_output["recommendation"])
        elif workflow.intent == "support_ticket" and isinstance(operations_output, dict):
            ticket = operations_output.get("ticket")
            ticket_result = ticket.get("result") if isinstance(ticket, dict) else None
            workflow.final_response = (
                f"Support ticket created: {ticket_result}"
                if ticket_result is not None
                else "The support ticket could not be created."
            )
        elif isinstance(operations_output, dict):
            result = operations_output.get("result")
            workflow.final_response = (
                f"Order lookup completed: {result}"
                if result is not None
                else "The order lookup could not be completed."
            )
        elif isinstance(knowledge_output, dict):
            workflow.final_response = str(
                knowledge_output.get("answer", "No grounded answer was available.")
            )
        else:
            workflow.final_response = "The bounded workflow completed."
        workflow.status = AgentExecutionStatus.COMPLETED
        workflow.cursor = len(workflow.plan.route)
        await _checkpoint(
            session,
            execution_id=execution.id,
            node="final",
            workflow=workflow,
            output={"final_response": workflow.final_response},
            status="completed",
        )
        return {"workflow": workflow.model_dump(mode="json"), "next_node": END}

    builder.add_node("supervisor", supervisor)
    builder.add_node("operations", operations)
    builder.add_node("knowledge", knowledge)
    builder.add_node("research", research)
    builder.add_node("analysis", analysis)
    builder.add_node("report", report)
    builder.add_node("final", final)
    builder.add_edge(START, "supervisor")
    routes = {node: node for node in SPECIALIST_NODES}
    builder.add_conditional_edges("supervisor", lambda state: state["next_node"], routes)
    for node in SPECIALIST_NODES - {"final"}:
        builder.add_conditional_edges(node, lambda state: state["next_node"], routes)
    builder.add_edge("final", END)
    return builder.compile()


async def _invoke_graph_with_timeout(
    graph,
    *,
    state: AgentWorkflowState,
    settings,
) -> dict[str, Any]:
    async with asyncio.timeout(settings.agent_workflow_timeout_seconds):
        return await graph.ainvoke(
            {"workflow": state.model_dump(mode="json"), "next_node": "supervisor"},
            {"recursion_limit": settings.agent_max_nodes_per_workflow + 4},
        )


def classify_workflow(request: str, *, workflow_type: str = "auto") -> AgentPlan:
    normalized = request.casefold()
    has_order = ORDER_ID_PATTERN.search(request) is not None
    if workflow_type == "support_ticket" or "ticket" in normalized:
        return AgentPlan(
            intent="support_ticket",
            complexity="multi_step",
            route=["operations", "final"],
            required_tools=["get_order_status", "create_support_ticket"],
            approval_risk="possible",
            reason="The request requires verified order context and a controlled ticket action.",
        )
    complaint = workflow_type == "complaint_investigation" or any(
        term in normalized for term in ("complaint", "refund", "resolution")
    )
    if complaint and has_order:
        return AgentPlan(
            intent="complaint_investigation",
            complexity="multi_step",
            route=["operations", "knowledge", "analysis", "report", "final"],
            required_tools=["get_order_status", "search_company_policy"],
            approval_risk="possible",
            reason="The request combines order facts, policy evidence, analysis, and reporting.",
        )
    if workflow_type == "order_lookup" or (has_order and "policy" not in normalized):
        return AgentPlan(
            intent="order_lookup",
            complexity="simple",
            route=["operations", "final"],
            required_tools=["get_order_status"],
            approval_risk="none",
            reason="The request can be satisfied by one authorized order lookup.",
        )
    if any(term in normalized for term in ("policy", "knowledge", "document")):
        return AgentPlan(
            intent="knowledge_query",
            complexity="simple",
            route=["knowledge", "final"],
            required_tools=["search_company_policy"],
            approval_risk="none",
            reason="The request is an enterprise knowledge question.",
        )
    if any(term in normalized for term in ("research", "public source", "market")):
        return AgentPlan(
            intent="controlled_research",
            complexity="multi_step",
            route=["research", "analysis", "report", "final"],
            approval_risk="none",
            reason="The request requires controlled research, analysis, and reporting.",
        )
    return AgentPlan(
        intent="analysis_report",
        complexity="multi_step",
        route=["analysis", "report", "final"],
        approval_risk="none",
        reason="The request requires bounded analysis and a structured report.",
    )


def _validate_plan(plan: AgentPlan, user: User) -> None:
    settings = get_settings()
    if len(plan.route) > settings.agent_max_nodes_per_workflow:
        raise ValueError("The workflow plan exceeds the configured node limit.")
    if not set(plan.route).issubset(SPECIALIST_NODES) or plan.route[-1] != "final":
        raise ValueError("The workflow plan contains an invalid route.")
    permissions = {item.code for item in user.role.permissions}
    available = {
        definition.name
        for definition in get_tool_registry().available_for(permissions)
    }
    if not set(plan.required_tools).issubset(available):
        raise ValueError("The workflow plan requests an unauthorized tool.")


async def _complete_node(
    session: AsyncSession,
    execution_id: str,
    workflow: AgentWorkflowState,
    node: str,
    output: dict[str, object],
) -> GraphState:
    assert workflow.plan is not None
    workflow.cursor += 1
    next_node = workflow.plan.route[workflow.cursor]
    await _checkpoint(
        session,
        execution_id=execution_id,
        node=node,
        workflow=workflow,
        output=output,
    )
    return {"workflow": workflow.model_dump(mode="json"), "next_node": next_node}


async def _checkpoint(
    session: AsyncSession,
    *,
    execution_id: str,
    node: str,
    workflow: AgentWorkflowState,
    output: dict[str, object],
    status: str = "completed",
) -> None:
    execution = await session.get(AgentExecution, execution_id)
    if execution is None:
        raise RuntimeError("The agent execution no longer exists.")
    sequence = (
        await session.scalar(
            select(func.coalesce(func.max(AgentCheckpoint.sequence), 0)).where(
                AgentCheckpoint.execution_id == execution_id
            )
        )
        or 0
    ) + 1
    serialized_state = redact_payload(workflow.model_dump(mode="json"))
    session.add(
        AgentCheckpoint(
            execution_id=execution_id,
            sequence=sequence,
            node=node,
            status=status,
            state_version=workflow.schema_version,
            state=serialized_state,
            output=redact_payload(output),
            error_code=None,
            error_detail=None,
            created_at=datetime.now(UTC),
        )
    )
    execution.intent = workflow.intent
    execution.route = workflow.plan.route if workflow.plan else []
    execution.route_reason = workflow.plan.reason if workflow.plan else None
    execution.current_node = node
    execution.state = serialized_state
    execution.updated_at = datetime.now(UTC)
    await session.commit()
    await get_memory_repository().set_workflow_state(
        user_id=workflow.requester_user_id,
        workflow_id=execution_id,
        state=serialized_state,
    )


async def _ensure_active(session: AsyncSession, execution_id: str) -> None:
    execution = await session.get(AgentExecution, execution_id)
    if execution is None or execution.cancel_requested:
        raise WorkflowCancelled


async def list_agent_executions(
    session: AsyncSession,
    *,
    user: User,
    status: AgentExecutionStatus | None,
    workflow_type: str | None,
    limit: int,
) -> AgentExecutionListResponse:
    filters = []
    if not _can_monitor_all(user):
        filters.append(AgentExecution.requester_user_id == user.id)
    if status is not None:
        filters.append(AgentExecution.status == status)
    if workflow_type is not None:
        filters.append(AgentExecution.workflow_type == workflow_type)
    total = (
        await session.scalar(
            select(func.count()).select_from(AgentExecution).where(*filters)
        )
        or 0
    )
    records = (
        await session.scalars(
            select(AgentExecution)
            .where(*filters)
            .order_by(AgentExecution.created_at.desc(), AgentExecution.id)
            .limit(limit)
        )
    ).all()
    return AgentExecutionListResponse(
        items=[_summary(record) for record in records],
        total=total,
    )


async def get_agent_execution(
    session: AsyncSession,
    *,
    execution_id: str,
    user: User,
) -> AgentExecutionResponse:
    execution = await session.scalar(
        select(AgentExecution)
        .options(selectinload(AgentExecution.checkpoints))
        .where(AgentExecution.id == execution_id)
    )
    if execution is None or (
        execution.requester_user_id != user.id and not _can_monitor_all(user)
    ):
        raise _execution_not_found()
    return _response(execution)


async def cancel_agent_execution(
    session: AsyncSession,
    *,
    execution_id: str,
    user: User,
) -> AgentExecutionResponse:
    execution = await session.scalar(
        select(AgentExecution)
        .options(selectinload(AgentExecution.checkpoints))
        .where(AgentExecution.id == execution_id)
    )
    if execution is None or (
        execution.requester_user_id != user.id
        and PermissionCode.ADMIN_MANAGE not in _permission_codes(user)
    ):
        raise _execution_not_found()
    status = AgentExecutionStatus(execution.status)
    if status in TERMINAL_AGENT_STATUSES:
        return _response(execution)
    execution.cancel_requested = True
    from app.services.approvals import cancel_workflow_approvals

    await cancel_workflow_approvals(
        session,
        workflow_id=execution.id,
        actor=user,
    )
    if status == AgentExecutionStatus.STARTING:
        await _finish_cancelled(session, execution)
    else:
        execution.updated_at = datetime.now(UTC)
        await session.commit()
    execution = await session.scalar(
        select(AgentExecution)
        .options(selectinload(AgentExecution.checkpoints))
        .where(AgentExecution.id == execution_id)
    )
    assert execution is not None
    return _response(execution)


async def prepare_agent_resume(
    session: AsyncSession,
    *,
    execution_id: str,
    user: User,
) -> AgentExecution:
    execution = await session.get(AgentExecution, execution_id)
    if execution is None or (
        execution.requester_user_id != user.id
        and PermissionCode.ADMIN_MANAGE not in _permission_codes(user)
    ):
        raise _execution_not_found()
    status = AgentExecutionStatus(execution.status)
    if status not in {AgentExecutionStatus.FAILED, AgentExecutionStatus.TIMED_OUT}:
        raise AppError(
            status_code=409,
            code="workflow_resume_invalid",
            title="Workflow cannot be resumed",
            detail="Only failed or timed-out workflows can be resumed.",
        )
    _transition(execution, AgentExecutionStatus.STARTING)
    execution.cancel_requested = False
    execution.error_code = None
    execution.error_detail = None
    execution.completed_at = None
    execution.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(execution)
    return execution


async def prepare_agent_approval_resume(
    session: AsyncSession,
    *,
    execution_id: str,
) -> AgentExecution:
    execution = await session.get(AgentExecution, execution_id)
    if execution is None or execution.status != AgentExecutionStatus.WAITING_APPROVAL:
        raise AppError(
            status_code=409,
            code="workflow_approval_resume_invalid",
            title="Workflow cannot resume",
            detail="The workflow is not waiting for this approval.",
        )
    _transition(execution, AgentExecutionStatus.STARTING)
    state = dict(execution.state)
    state["status"] = AgentExecutionStatus.STARTING
    approval = dict(state.get("approval") or {})
    approval["status"] = "executed"
    state["approval"] = approval
    tool_execution_id = approval.get("tool_execution_id")
    tool_execution = (
        await session.get(ToolExecution, tool_execution_id)
        if isinstance(tool_execution_id, str)
        else None
    )
    if tool_execution is not None:
        receipt = {
            "status": tool_execution.status,
            "result": tool_execution.sanitized_result,
            "error_code": tool_execution.error_code,
            "error_detail": tool_execution.error_detail,
            "completed_at": (
                tool_execution.completed_at.isoformat()
                if tool_execution.completed_at is not None
                else None
            ),
            "duration_ms": tool_execution.duration_ms,
        }
        tool_results = [
            {**item, **receipt}
            if item.get("execution_id") == tool_execution.id
            else item
            for item in state.get("tool_results", [])
        ]
        state["tool_results"] = tool_results
        outputs = dict(state.get("outputs") or {})
        operations = dict(outputs.get("operations") or {})
        operations["ticket"] = {
            **dict(operations.get("ticket") or {}),
            **receipt,
        }
        outputs["operations"] = operations
        state["outputs"] = outputs
    execution.state = state
    execution.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(execution)
    return execution


def _transition(execution: AgentExecution, target: AgentExecutionStatus) -> None:
    current = AgentExecutionStatus(execution.status)
    if target not in TRANSITIONS[current]:
        raise RuntimeError(f"Invalid workflow transition: {current} -> {target}")
    execution.status = target


async def _finish_cancelled(
    session: AsyncSession,
    execution: AgentExecution,
) -> None:
    status = AgentExecutionStatus(execution.status)
    if status in TERMINAL_AGENT_STATUSES:
        return
    _transition(execution, AgentExecutionStatus.CANCELLED)
    execution.cancel_requested = True
    execution.current_node = execution.current_node or "cancelled"
    execution.updated_at = datetime.now(UTC)
    execution.completed_at = execution.updated_at
    await session.commit()
    WORKFLOW_RUNS.labels(
        workflow_type=execution.workflow_type,
        status=AgentExecutionStatus.CANCELLED,
    ).inc()


async def _fail_execution(
    session: AsyncSession,
    execution: AgentExecution,
    *,
    code: str,
    detail: str,
) -> None:
    await _finish_with_error(
        session,
        execution,
        status=AgentExecutionStatus.FAILED,
        code=code,
        detail=detail,
    )


async def _finish_with_error(
    session: AsyncSession,
    execution: AgentExecution,
    *,
    status: AgentExecutionStatus,
    code: str,
    detail: str,
) -> None:
    current = AgentExecutionStatus(execution.status)
    if current in TERMINAL_AGENT_STATUSES:
        return
    _transition(execution, status)
    execution.error_code = code
    execution.error_detail = detail
    execution.updated_at = datetime.now(UTC)
    execution.completed_at = execution.updated_at
    await session.commit()
    WORKFLOW_RUNS.labels(
        workflow_type=execution.workflow_type,
        status=status,
    ).inc()


def _can_monitor_all(user: User) -> bool:
    permissions = _permission_codes(user)
    return bool(
        {
            PermissionCode.ANALYTICS_READ,
            PermissionCode.ADMIN_MANAGE,
        }
        & permissions
    )


def _permission_codes(user: User) -> set[str]:
    return {item.code for item in user.role.permissions}


def _summary(execution: AgentExecution) -> AgentExecutionSummary:
    duration_ms = None
    if execution.started_at is not None:
        end = execution.completed_at or datetime.now(UTC)
        duration_ms = (end - execution.started_at).total_seconds() * 1000
    return AgentExecutionSummary(
        id=execution.id,
        trace_id=execution.trace_id,
        display_id=execution.display_id,
        workflow_type=execution.workflow_type,
        request=execution.request_text,
        intent=execution.intent,
        route=execution.route,
        status=execution.status,
        current_node=execution.current_node,
        created_at=execution.created_at,
        completed_at=execution.completed_at,
        duration_ms=duration_ms,
    )


def _response(execution: AgentExecution) -> AgentExecutionResponse:
    return AgentExecutionResponse(
        id=execution.id,
        trace_id=execution.trace_id,
        display_id=execution.display_id,
        requester_user_id=execution.requester_user_id,
        conversation_id=execution.conversation_id,
        workflow_type=execution.workflow_type,
        request=execution.request_text,
        priority=execution.priority,
        intent=execution.intent,
        route=execution.route,
        route_reason=execution.route_reason,
        status=execution.status,
        current_node=execution.current_node,
        state_version=execution.state_version,
        state=AgentWorkflowState.model_validate(execution.state),
        final_output=execution.final_output,
        error_code=execution.error_code,
        error_detail=execution.error_detail,
        cancel_requested=execution.cancel_requested,
        created_at=execution.created_at,
        started_at=execution.started_at,
        updated_at=execution.updated_at,
        completed_at=execution.completed_at,
        checkpoints=[
            AgentCheckpointResponse(
                id=item.id,
                sequence=item.sequence,
                node=item.node,
                status=item.status,
                output=item.output,
                error_code=item.error_code,
                error_detail=item.error_detail,
                created_at=item.created_at,
            )
            for item in execution.checkpoints
        ],
    )


def _execution_not_found() -> AppError:
    return AppError(
        status_code=404,
        code="agent_execution_not_found",
        title="Agent execution was not found",
        detail="The requested execution does not exist or is not available to the caller.",
    )

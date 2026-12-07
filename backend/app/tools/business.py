import json
import re
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.core.permissions import RoleName
from app.db.models import EmailDraft, EmailDraftRevision, SupportTicket, ToolExecution
from app.schemas.rag import RagQueryRequest, RagQueryResponse
from app.services.rag import execute_grounded_query
from app.tools.types import ToolError, ToolExecutionContext

ORDER_ID_PATTERN = re.compile(r"^ORD-[0-9]{4}$")
CUSTOMER_ID_PATTERN = re.compile(r"^CUS-[0-9]{4}$")
SIMULATED_SERVICES_AVAILABLE = True

ORDERS: dict[str, dict[str, object]] = {
    "ORD-1024": {
        "order_id": "ORD-1024",
        "customer_id": "CUS-1001",
        "status": "DELAYED",
        "promised_delivery_date": "2026-11-28",
        "last_update": "Carrier delay reported at the regional hub.",
        "amount": 64999.0,
        "currency": "INR",
    },
    "ORD-2048": {
        "order_id": "ORD-2048",
        "customer_id": "CUS-1002",
        "status": "DELIVERED",
        "promised_delivery_date": "2026-12-01",
        "last_update": "Delivered to the verified recipient.",
        "amount": 12999.0,
        "currency": "INR",
    },
}

CUSTOMERS: dict[str, dict[str, object]] = {
    "CUS-1001": {
        "customer_id": "CUS-1001",
        "display_name": "Demo Customer Alpha",
        "tier": "ENTERPRISE",
        "region": "South Asia",
        "contact_email": "alpha@example.invalid",
        "contact_phone": "+91-000-000-1001",
    },
    "CUS-1002": {
        "customer_id": "CUS-1002",
        "display_name": "Demo Customer Beta",
        "tier": "STANDARD",
        "region": "Europe",
        "contact_email": "beta@example.invalid",
        "contact_phone": "+00-000-000-1002",
    },
}


class ToolModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OrderLookupInput(ToolModel):
    order_id: str = Field(pattern=r"^ORD-[0-9]{4}$")


class OrderLookupOutput(ToolModel):
    order_id: str
    customer_id: str
    status: str
    promised_delivery_date: str
    last_update: str
    amount: float
    currency: str


class CustomerLookupInput(ToolModel):
    customer_id: str = Field(pattern=r"^CUS-[0-9]{4}$")
    include_contact: bool = False


class CustomerLookupOutput(ToolModel):
    customer_id: str
    display_name: str
    tier: str
    region: str
    contact_email: str | None = None
    contact_phone: str | None = None


class TicketPriority(StrEnum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    URGENT = "URGENT"


class SupportTicketInput(ToolModel):
    issue: str = Field(min_length=10, max_length=4000)
    priority: TicketPriority
    customer_id: str = Field(pattern=r"^CUS-[0-9]{4}$")


class SupportTicketOutput(ToolModel):
    ticket_id: str
    status: str
    created_at: datetime


class PolicySearchInput(ToolModel):
    question: str = Field(min_length=1, max_length=4000)
    collection_ids: list[str] = Field(default_factory=list, max_length=25)
    document_ids: list[str] = Field(default_factory=list, max_length=50)


class GroundingReference(ToolModel):
    reference_id: str = Field(min_length=1, max_length=100)
    fact: str = Field(min_length=1, max_length=1000)


class EmailDraftInput(ToolModel):
    customer_id: str = Field(pattern=r"^CUS-[0-9]{4}$")
    subject: str = Field(min_length=1, max_length=200)
    grounding_references: list[GroundingReference] = Field(min_length=1, max_length=20)
    action: Literal["draft"] = "draft"


class EmailDraftOutput(ToolModel):
    draft_id: str
    recipient_reference: str
    subject: str
    body: str
    revision: int
    status: Literal["DRAFT"]


class MarkDraftReadyInput(ToolModel):
    draft_id: str = Field(min_length=36, max_length=36)


class MarkDraftReadyOutput(ToolModel):
    draft_id: str
    status: Literal["READY_FOR_MANUAL_DELIVERY"]
    sent: Literal[False] = False


async def get_order_status(
    context: ToolExecutionContext,
    arguments: OrderLookupInput,
) -> OrderLookupOutput:
    _ensure_services_available()
    record = ORDERS.get(arguments.order_id)
    if record is None:
        raise ToolError(
            code="order_not_found",
            detail="The requested order does not exist in the controlled order service.",
        )
    return OrderLookupOutput.model_validate(record)


async def get_customer_details(
    context: ToolExecutionContext,
    arguments: CustomerLookupInput,
) -> CustomerLookupOutput:
    _ensure_services_available()
    record = CUSTOMERS.get(arguments.customer_id)
    if record is None:
        raise ToolError(
            code="customer_not_found",
            detail="The requested customer does not exist in the controlled customer service.",
        )
    allowed_contact_roles = {
        RoleName.ADMIN,
        RoleName.MANAGER,
        RoleName.SUPPORT_AGENT,
    }
    if arguments.include_contact and context.user.role.name not in allowed_contact_roles:
        raise ToolError(
            code="forbidden_personal_data",
            detail="The caller is not authorized to access customer contact fields.",
        )
    visible = dict(record)
    if not arguments.include_contact:
        visible["contact_email"] = None
        visible["contact_phone"] = None
    return CustomerLookupOutput.model_validate(visible)


async def create_support_ticket(
    context: ToolExecutionContext,
    arguments: SupportTicketInput,
) -> SupportTicketOutput:
    _ensure_services_available()
    if arguments.customer_id not in CUSTOMERS:
        raise ToolError(
            code="customer_not_found",
            detail="The ticket customer does not exist in the controlled customer service.",
        )
    now = datetime.now(UTC)
    ticket = SupportTicket(
        ticket_number=f"TKT-{uuid.uuid4().hex[:8].upper()}",
        issue=arguments.issue,
        priority=arguments.priority,
        customer_id=arguments.customer_id,
        status="OPEN",
        created_by_user_id=context.user.id,
        idempotency_key=context.idempotency_key,
        created_at=now,
    )
    context.session.add(ticket)
    await context.session.flush()
    return SupportTicketOutput(
        ticket_id=ticket.ticket_number,
        status=ticket.status,
        created_at=now,
    )


async def search_company_policy(
    context: ToolExecutionContext,
    arguments: PolicySearchInput,
) -> RagQueryResponse:
    return await execute_grounded_query(
        context.session,
        user=context.user,
        request=RagQueryRequest(
            question=arguments.question,
            collection_ids=arguments.collection_ids,
            document_ids=arguments.document_ids,
        ),
    )


async def draft_customer_email(
    context: ToolExecutionContext,
    arguments: EmailDraftInput,
) -> EmailDraftOutput:
    _ensure_services_available()
    customer = CUSTOMERS.get(arguments.customer_id)
    if customer is None:
        raise ToolError(
            code="customer_not_found",
            detail="The draft recipient does not exist in the controlled customer service.",
        )
    for reference in arguments.grounding_references:
        await _validate_grounding_reference(context, reference)
    now = datetime.now(UTC)
    body = "\n\n".join(reference.fact for reference in arguments.grounding_references)
    draft = EmailDraft(
        customer_id=arguments.customer_id,
        recipient_reference=arguments.customer_id,
        subject=arguments.subject,
        status="DRAFT",
        created_by_user_id=context.user.id,
        created_at=now,
    )
    context.session.add(draft)
    await context.session.flush()
    context.session.add(
        EmailDraftRevision(
            draft_id=draft.id,
            revision=1,
            body=body,
            grounding_references=[
                reference.reference_id for reference in arguments.grounding_references
            ],
            created_at=now,
        )
    )
    return EmailDraftOutput(
        draft_id=draft.id,
        recipient_reference=arguments.customer_id,
        subject=arguments.subject,
        body=body,
        revision=1,
        status="DRAFT",
    )


async def mark_email_draft_ready(
    context: ToolExecutionContext,
    arguments: MarkDraftReadyInput,
) -> MarkDraftReadyOutput:
    draft = await context.session.get(EmailDraft, arguments.draft_id)
    if draft is None:
        raise ToolError(
            code="draft_not_found",
            detail="The requested email draft does not exist.",
        )
    if draft.status != "DRAFT":
        raise ToolError(
            code="draft_transition_invalid",
            detail="Only a draft can be marked ready for manual delivery.",
        )
    draft.status = "READY_FOR_MANUAL_DELIVERY"
    return MarkDraftReadyOutput(draft_id=draft.id, status=draft.status)


def _ensure_services_available() -> None:
    if not SIMULATED_SERVICES_AVAILABLE:
        raise ToolError(
            code="business_service_unavailable",
            detail="The simulated business service is temporarily unavailable.",
        )


def ticket_requires_approval(arguments: SupportTicketInput) -> bool:
    policy_terms = {"security breach", "legal", "regulatory", "data loss"}
    return arguments.priority in {TicketPriority.HIGH, TicketPriority.URGENT} or any(
        term in arguments.issue.casefold() for term in policy_terms
    )


async def _validate_grounding_reference(
    context: ToolExecutionContext,
    reference: GroundingReference,
) -> None:
    if not reference.reference_id.startswith("tool:"):
        raise ToolError(
            code="grounding_reference_invalid",
            detail="Email facts must reference a completed verified tool execution.",
        )
    execution_id = reference.reference_id.removeprefix("tool:")
    execution = await context.session.scalar(
        select(ToolExecution).where(
            ToolExecution.id == execution_id,
            ToolExecution.caller_user_id == context.user.id,
            ToolExecution.status == "completed",
        )
    )
    serialized = (
        json.dumps(execution.sanitized_result)
        if execution is not None and execution.sanitized_result is not None
        else ""
    )
    if reference.fact.casefold() not in serialized.casefold():
        raise ToolError(
            code="unsupported_draft_fact",
            detail="An email fact is not supported by its verified tool result.",
        )

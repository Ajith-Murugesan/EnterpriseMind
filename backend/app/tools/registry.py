import re
from functools import lru_cache

from app.core.config import get_settings
from app.core.permissions import PermissionCode
from app.schemas.rag import RagQueryResponse
from app.tools.business import (
    CustomerLookupInput,
    CustomerLookupOutput,
    EmailDraftInput,
    EmailDraftOutput,
    MarkDraftReadyInput,
    MarkDraftReadyOutput,
    OrderLookupInput,
    OrderLookupOutput,
    PolicySearchInput,
    SupportTicketInput,
    SupportTicketOutput,
    create_support_ticket,
    draft_customer_email,
    get_customer_details,
    get_order_status,
    mark_email_draft_ready,
    search_company_policy,
    ticket_requires_approval,
)
from app.tools.types import (
    ApprovalPolicy,
    SideEffectClass,
    ToolDefinition,
)
from app.tools.web_search import WebSearchInput, WebSearchOutput, search_public_web

TOOL_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{2,99}$")
VERSION_PATTERN = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


class ToolRegistry:
    def __init__(self, definitions: list[ToolDefinition]) -> None:
        self._definitions: dict[str, ToolDefinition] = {}
        for definition in definitions:
            self._validate(definition)
            if definition.name in self._definitions:
                raise ValueError(f"Duplicate tool name: {definition.name}")
            self._definitions[definition.name] = definition

    def get(self, name: str) -> ToolDefinition | None:
        definition = self._definitions.get(name)
        return definition if definition is not None and definition.enabled else None

    def available_for(self, permissions: set[str]) -> list[ToolDefinition]:
        return [
            definition
            for definition in self._definitions.values()
            if definition.enabled
            and {permission.value for permission in definition.permissions}.issubset(permissions)
        ]

    @staticmethod
    def _validate(definition: ToolDefinition) -> None:
        if not TOOL_NAME_PATTERN.fullmatch(definition.name):
            raise ValueError(f"Invalid tool name: {definition.name}")
        if not definition.description.strip():
            raise ValueError(f"Tool {definition.name} requires a description.")
        if not VERSION_PATTERN.fullmatch(definition.version):
            raise ValueError(f"Tool {definition.name} has an invalid semantic version.")
        if definition.timeout_seconds <= 0:
            raise ValueError(f"Tool {definition.name} requires a positive timeout.")
        if (
            definition.approval_policy == ApprovalPolicy.CONDITIONAL
            and definition.approval_predicate is None
        ):
            raise ValueError(f"Tool {definition.name} requires an approval predicate.")


@lru_cache
def get_tool_registry() -> ToolRegistry:
    timeout = get_settings().tool_default_timeout_seconds
    execute = frozenset({PermissionCode.TOOL_EXECUTE})
    document_read = frozenset(
        {PermissionCode.TOOL_EXECUTE, PermissionCode.DOCUMENT_READ}
    )
    definitions: list[ToolDefinition] = [
        ToolDefinition(
            name="get_order_status",
            description="Read a controlled simulated order status.",
            version="1.0.0",
            input_model=OrderLookupInput,
            output_model=OrderLookupOutput,
            handler=get_order_status,
            permissions=execute,
            side_effect=SideEffectClass.READ,
            timeout_seconds=timeout,
            approval_policy=ApprovalPolicy.NEVER,
        ),
        ToolDefinition(
            name="get_customer_details",
            description="Read permitted fields from a simulated customer record.",
            version="1.0.0",
            input_model=CustomerLookupInput,
            output_model=CustomerLookupOutput,
            handler=get_customer_details,
            permissions=execute,
            side_effect=SideEffectClass.READ,
            timeout_seconds=timeout,
            approval_policy=ApprovalPolicy.NEVER,
        ),
        ToolDefinition(
            name="create_support_ticket",
            description="Create an idempotent simulated customer support ticket.",
            version="1.0.0",
            input_model=SupportTicketInput,
            output_model=SupportTicketOutput,
            handler=create_support_ticket,
            permissions=execute,
            side_effect=SideEffectClass.WRITE,
            timeout_seconds=timeout,
            approval_policy=ApprovalPolicy.CONDITIONAL,
            approval_predicate=ticket_requires_approval,
        ),
        ToolDefinition(
            name="search_company_policy",
            description="Run authorized grounded company-policy retrieval.",
            version="1.0.0",
            input_model=PolicySearchInput,
            output_model=RagQueryResponse,
            handler=search_company_policy,
            permissions=document_read,
            side_effect=SideEffectClass.READ,
            timeout_seconds=timeout,
            approval_policy=ApprovalPolicy.NEVER,
        ),
        ToolDefinition(
            name="draft_customer_email",
            description="Create an evidence-grounded customer email draft without sending.",
            version="1.0.0",
            input_model=EmailDraftInput,
            output_model=EmailDraftOutput,
            handler=draft_customer_email,
            permissions=execute,
            side_effect=SideEffectClass.WRITE,
            timeout_seconds=timeout,
            approval_policy=ApprovalPolicy.NEVER,
        ),
        ToolDefinition(
            name="mark_email_draft_ready",
            description="Mark a reviewed draft ready for manual delivery without sending it.",
            version="1.0.0",
            input_model=MarkDraftReadyInput,
            output_model=MarkDraftReadyOutput,
            handler=mark_email_draft_ready,
            permissions=execute,
            side_effect=SideEffectClass.WRITE,
            timeout_seconds=timeout,
            approval_policy=ApprovalPolicy.ALWAYS,
        ),
        ToolDefinition(
            name="web_search",
            description="Search bounded public web sources through Tavily.",
            version="1.0.0",
            input_model=WebSearchInput,
            output_model=WebSearchOutput,
            handler=search_public_web,
            permissions=execute,
            side_effect=SideEffectClass.READ,
            timeout_seconds=timeout,
            approval_policy=ApprovalPolicy.NEVER,
        ),
    ]
    return ToolRegistry(definitions)

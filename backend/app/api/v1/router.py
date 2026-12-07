from fastapi import APIRouter

from app.api.v1 import (
    agents,
    approvals,
    auth,
    chat,
    documents,
    guardrails,
    health,
    llm,
    memory,
    search,
    tools,
)

router = APIRouter()
router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
router.include_router(health.router, prefix="/health", tags=["Health"])
router.include_router(llm.router, prefix="/llm", tags=["LLM platform"])
router.include_router(chat.router, prefix="/chat", tags=["Conversational assistant"])
router.include_router(documents.router, prefix="/documents", tags=["Documents"])
router.include_router(search.router, prefix="/rag", tags=["Enterprise search"])
router.include_router(tools.router, prefix="/tools", tags=["Business tools"])
router.include_router(agents.router, prefix="/agents", tags=["Agent workflows"])
router.include_router(approvals.router, prefix="/approvals", tags=["Human approvals"])
router.include_router(guardrails.router, prefix="/guardrails", tags=["Guardrails"])
router.include_router(memory.router, prefix="/memory", tags=["Memory"])

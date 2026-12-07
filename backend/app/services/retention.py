from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import (
    AgentCheckpoint,
    AgentExecution,
    Conversation,
    GuardrailDecision,
    MemoryCleanupRun,
    ModelTrace,
)

TERMINAL_WORKFLOW_STATUSES = {"completed", "failed", "cancelled", "timed_out"}


def retention_matrix() -> dict[str, int | str]:
    settings = get_settings()
    return {
        "conversations_days": settings.conversation_retention_days,
        "deleted_conversation_grace_days": settings.deleted_conversation_grace_days,
        "checkpoints_days": settings.checkpoint_retention_days,
        "model_traces_days": settings.model_trace_retention_days,
        "guardrail_decisions_days": settings.guardrail_decision_retention_days,
        "approval_records": "preserved",
    }


async def run_retention_cleanup(
    session: AsyncSession,
    *,
    requested_by_user_id: str,
    dry_run: bool,
) -> MemoryCleanupRun:
    now = datetime.now(UTC)
    settings = get_settings()
    run = MemoryCleanupRun(
        requested_by_user_id=requested_by_user_id,
        dry_run=dry_run,
        status="running",
        counts={},
        error_detail=None,
        started_at=now,
        completed_at=None,
    )
    session.add(run)
    await session.commit()
    try:
        conversation_cutoff = now - timedelta(days=settings.conversation_retention_days)
        deletion_cutoff = now - timedelta(days=settings.deleted_conversation_grace_days)
        checkpoint_cutoff = now - timedelta(days=settings.checkpoint_retention_days)
        trace_cutoff = now - timedelta(days=settings.model_trace_retention_days)
        guardrail_cutoff = now - timedelta(days=settings.guardrail_decision_retention_days)

        conversations_to_schedule = (
            await session.scalar(
                select(func.count())
                .select_from(Conversation)
                .where(
                    Conversation.status.in_(["active", "archived"]),
                    Conversation.updated_at < conversation_cutoff,
                )
            )
            or 0
        )
        conversations_to_delete = (
            await session.scalar(
                select(func.count())
                .select_from(Conversation)
                .where(
                    Conversation.status == "deleted",
                    Conversation.deleted_at < deletion_cutoff,
                )
            )
            or 0
        )
        trace_count = (
            await session.scalar(
                select(func.count())
                .select_from(ModelTrace)
                .where(ModelTrace.created_at < trace_cutoff)
            )
            or 0
        )
        guardrail_count = (
            await session.scalar(
                select(func.count())
                .select_from(GuardrailDecision)
                .where(GuardrailDecision.created_at < guardrail_cutoff)
            )
            or 0
        )
        old_checkpoints = (
            await session.execute(
                select(
                    AgentCheckpoint.id,
                    AgentCheckpoint.execution_id,
                    AgentCheckpoint.sequence,
                )
                .join(AgentExecution, AgentExecution.id == AgentCheckpoint.execution_id)
                .where(
                    AgentCheckpoint.created_at < checkpoint_cutoff,
                    AgentExecution.status.in_(TERMINAL_WORKFLOW_STATUSES),
                )
            )
        ).all()
        latest_sequences = dict(
            (
                await session.execute(
                    select(
                        AgentCheckpoint.execution_id,
                        func.max(AgentCheckpoint.sequence),
                    ).group_by(AgentCheckpoint.execution_id)
                )
            ).all()
        )
        checkpoint_ids = [
            checkpoint_id
            for checkpoint_id, execution_id, sequence in old_checkpoints
            if sequence != latest_sequences.get(execution_id)
        ]
        counts = {
            "conversations_scheduled": conversations_to_schedule,
            "conversations_deleted": conversations_to_delete,
            "checkpoints_deleted": len(checkpoint_ids),
            "model_traces_deleted": trace_count,
            "guardrail_decisions_deleted": guardrail_count,
        }
        if not dry_run:
            await session.execute(
                update(Conversation)
                .where(
                    Conversation.status.in_(["active", "archived"]),
                    Conversation.updated_at < conversation_cutoff,
                )
                .values(status="deleted", deleted_at=now, updated_at=now)
            )
            await session.execute(
                delete(Conversation).where(
                    Conversation.status == "deleted",
                    Conversation.deleted_at < deletion_cutoff,
                )
            )
            if checkpoint_ids:
                await session.execute(
                    delete(AgentCheckpoint).where(AgentCheckpoint.id.in_(checkpoint_ids))
                )
            await session.execute(delete(ModelTrace).where(ModelTrace.created_at < trace_cutoff))
            await session.execute(
                delete(GuardrailDecision).where(
                    GuardrailDecision.created_at < guardrail_cutoff
                )
            )
        run.counts = counts
        run.status = "completed"
        run.completed_at = datetime.now(UTC)
        await session.commit()
        await session.refresh(run)
        return run
    except SQLAlchemyError as error:
        await session.rollback()
        persisted = await session.get(MemoryCleanupRun, run.id)
        if persisted is not None:
            persisted.status = "failed"
            persisted.error_detail = str(error)[:500]
            persisted.completed_at = datetime.now(UTC)
            await session.commit()
        raise AppError(
            status_code=503,
            code="memory_cleanup_failed",
            title="Memory cleanup failed",
            detail="The retention cleanup could not be completed.",
        ) from error

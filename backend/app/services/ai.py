"""Read-only orchestration for advisory AI generation."""

from threading import BoundedSemaphore

from sqlalchemy.orm import Session

from app.db.types import utc_now
from app.schemas.ai import (
    AIResponse,
    DashboardNarrativeRequest,
)
from app.services.ai_context import (
    build_claim_context,
    build_dashboard_context,
)
from app.services.hosted_ai_quota import (
    hosted_ai_quota,
)
from app.services.hosted_ai_context import (
    restrict_hosted_context,
)
from app.services.ai_prompts import (
    CLAIM_SUMMARY_PROMPT,
    DASHBOARD_NARRATIVE_PROMPT,
    HOSTED_CLAIM_SUMMARY_PROMPT,
    HOSTED_DASHBOARD_NARRATIVE_PROMPT,
)
from app.services.llm import (
    LLMSettings,
    LLMResponseError,
    generate_completion,
    get_llm_settings,
)


_generation_slots = BoundedSemaphore(1)


class AIBusyError(RuntimeError):
    """AI generation capacity is currently occupied."""


def generate_advisory(
    *,
    task: str,
    prompt: str,
    context: dict,
    settings: LLMSettings,
) -> AIResponse:
    acquired = _generation_slots.acquire(
        blocking=False
    )

    if not acquired:
        raise AIBusyError(
            "Another AI request is currently running"
        )

    try:
        if settings.hosted_demo:
            context = restrict_hosted_context(
                task,
                context,
            )

            hosted_ai_quota.reserve()

        content = generate_completion(
            system_prompt=prompt,
            context=context,
            settings=settings,
        )

        if "\x00" in content:
            raise LLMResponseError(
                "Invalid AI response"
            )

        return AIResponse(
            task=task,
            content=content,
            model=settings.model,
            generated_at=utc_now(),
        )

    finally:
        _generation_slots.release()


def generate_claim_summary(
    db: Session,
    *,
    claim_id: int,
) -> AIResponse:
    settings = get_llm_settings()

    try:
        context = build_claim_context(
            db,
            claim_id=claim_id,
            settings=settings,
        )
    finally:
        db.rollback()

    return generate_advisory(
        task="claim_summary",
        prompt=(
            HOSTED_CLAIM_SUMMARY_PROMPT
            if settings.hosted_demo
            else CLAIM_SUMMARY_PROMPT
        ),
        context=context,
        settings=settings,
    )


def generate_dashboard_narrative(
    db: Session,
    *,
    payload: DashboardNarrativeRequest,
) -> AIResponse:
    settings = get_llm_settings()

    try:
        context = build_dashboard_context(
            db,
            start_date=payload.start_date,
            end_date=payload.end_date,
            account_id=payload.account_id,
            payer_name=payload.payer_name,
        )
    finally:
        db.rollback()

    return generate_advisory(
        task="dashboard_narrative",
        prompt=(
            HOSTED_DASHBOARD_NARRATIVE_PROMPT
            if settings.hosted_demo
            else DASHBOARD_NARRATIVE_PROMPT
        ),
        context=context,
        settings=settings,
    )

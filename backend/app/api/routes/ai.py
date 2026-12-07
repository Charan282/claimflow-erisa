"""Authenticated advisory AI endpoints."""

from collections import OrderedDict, deque
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
)
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentSession
from app.api.origin import require_trusted_origin
from app.core.demo_policy import require_demo_ai_permission
from app.db.session import get_db
from app.schemas.ai import (
    AIResponse,
    DashboardNarrativeRequest,
)
from app.services.ai import (
    AIBusyError,
    generate_claim_summary,
    generate_dashboard_narrative,
)
from app.services.claim_detail import ClaimNotFoundError
from app.services.dashboard import DashboardValidationError
from app.services.hosted_ai_quota import (
    HostedAIQuotaExceeded,
)
from app.services.llm import (
    LLMRateLimitError,
    LLMResponseError,
    LLMUnavailableError,
)


router = APIRouter(
    prefix="/api/ai",
    tags=["Advisory AI"],
    dependencies=[
        Depends(require_trusted_origin),
    ],
)


class AIRateLimiter:
    """Bounded per-analyst sliding-window throttling."""

    def __init__(
        self,
        limit: int = 5,
        window_seconds: int = 60,
        max_analysts: int = 10000,
    ):
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_analysts = max_analysts
        self.entries = OrderedDict()
        self.lock = Lock()

    def check(self, analyst_id: int) -> None:
        now = monotonic()
        cutoff = now - self.window_seconds

        with self.lock:
            if analyst_id not in self.entries:
                if len(self.entries) >= self.max_analysts:
                    self.entries.popitem(last=False)

                self.entries[analyst_id] = deque()

            timestamps = self.entries[analyst_id]

            self.entries.move_to_end(analyst_id)

            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= self.limit:
                raise HTTPException(
                    status_code=429,
                    detail=(
                        "AI request limit reached. "
                        "Please try again shortly."
                    ),
                    headers={
                        "Retry-After": str(
                            self.window_seconds
                        )
                    },
                )

            timestamps.append(now)


ai_rate_limiter = AIRateLimiter()

DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]

ClaimID = Annotated[
    int,
    Path(gt=0),
]


def provider_error(exc: Exception) -> HTTPException:
    if isinstance(exc, LLMRateLimitError):
        return HTTPException(
            status_code=429,
            detail=(
                "The AI provider is temporarily rate limited. "
                "Please try again later."
            ),
            headers={
                "Retry-After": str(exc.retry_after),
            },
        )

    if isinstance(exc, HostedAIQuotaExceeded):
        return HTTPException(
            status_code=429,
            detail=(
                "Hosted AI request quota reached. "
                "Please try again later."
            ),
            headers={
                "Retry-After": str(exc.retry_after),
            },
        )

    if isinstance(exc, AIBusyError):
        return HTTPException(
            status_code=429,
            detail=(
                "AI is processing another request. "
                "Please try again shortly."
            ),
            headers={"Retry-After": "5"},
        )

    if isinstance(exc, LLMResponseError):
        return HTTPException(
            status_code=502,
            detail=(
                "AI returned an unusable response. "
                "Please try again."
            ),
        )

    return HTTPException(
        status_code=503,
        detail=(
            "AI provider is unavailable. "
            "Your claim records remain accessible."
        ),
    )


@router.post(
    "/claims/{claim_id}/summary",
    response_model=AIResponse,
)
def claim_summary(
    claim_id: ClaimID,
    session: CurrentSession,
    db: DatabaseSession,
):
    require_demo_ai_permission()

    ai_rate_limiter.check(
        session.analyst.id
    )

    try:
        return generate_claim_summary(
            db,
            claim_id=claim_id,
        )

    except ClaimNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Claim not found",
        ) from None

    except (
        AIBusyError,
        HostedAIQuotaExceeded,
        LLMUnavailableError,
        LLMResponseError,
    ) as exc:
        raise provider_error(exc) from None


@router.post(
    "/dashboard/narrative",
    response_model=AIResponse,
)
def dashboard_narrative(
    payload: DashboardNarrativeRequest,
    session: CurrentSession,
    db: DatabaseSession,
):
    require_demo_ai_permission()

    ai_rate_limiter.check(
        session.analyst.id
    )

    try:
        return generate_dashboard_narrative(
            db,
            payload=payload,
        )

    except DashboardValidationError:
        raise HTTPException(
            status_code=422,
            detail="Invalid dashboard filters",
        ) from None

    except (
        AIBusyError,
        HostedAIQuotaExceeded,
        LLMUnavailableError,
        LLMResponseError,
    ) as exc:
        raise provider_error(exc) from None

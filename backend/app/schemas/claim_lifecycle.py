"""Request and response contracts for claim lifecycle operations."""

from datetime import UTC, datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.core.enums import ClaimStatus


class LifecycleRequest(BaseModel):
    """Common validation and concurrency protection."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    expected_status: ClaimStatus

    expected_workflow_updated_at: datetime | None

    @field_validator("expected_workflow_updated_at")
    @classmethod
    def validate_workflow_timestamp(
        cls,
        value: datetime | None,
    ) -> datetime | None:

        if value is None:
            return None

        if (
            value.tzinfo is None
            or value.utcoffset() is None
        ):
            raise ValueError(
                "Workflow timestamp must include a timezone"
            )

        return value.astimezone(UTC)


class ChangeClaimStatusRequest(LifecycleRequest):
    """Request to perform a normal status transition."""

    new_status: ClaimStatus

    reason: str | None = Field(
        default=None,
        min_length=1,
        max_length=2000,
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(
        cls,
        value: str | None,
    ) -> str | None:

        if value is None:
            return None

        if not value.strip() or "\x00" in value:
            raise ValueError(
                "Reason must contain valid text"
            )

        return value


class ReopenClaimRequest(LifecycleRequest):
    """Request to reopen a closed claim."""

    reason: str = Field(
        min_length=1,
        max_length=2000,
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(
        cls,
        value: str,
    ) -> str:

        if not value.strip() or "\x00" in value:
            raise ValueError(
                "Reopening reason must contain valid text"
            )

        return value


class ClaimLifecycleResponse(BaseModel):
    """Result of a successful lifecycle operation."""

    claim_id: int
    previous_status: ClaimStatus
    status: ClaimStatus
    workflow_updated_at: datetime
    audit_id: int


class ClaimStatusHistoryItem(BaseModel):
    """Historical lifecycle operation."""

    audit_id: int
    action: str
    previous_status: ClaimStatus
    status: ClaimStatus
    analyst_id: int
    reason: str | None
    created_at: datetime


class ClaimStatusHistoryResponse(BaseModel):
    """Paginated claim lifecycle history."""

    claim_id: int
    status: ClaimStatus
    workflow_updated_at: datetime | None

    items: list[ClaimStatusHistoryItem]

    total: int
    offset: int
    limit: int

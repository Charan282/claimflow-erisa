"""Public response contracts for the analyst queue."""

from datetime import date

from pydantic import BaseModel, ConfigDict


class QueueItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    claim_id: int
    account_id: str
    claim_number: str
    hospital_name: str
    payer_name: str | None
    status: str
    expected_amount_cents: int
    recovered_amount_cents: int
    outstanding_amount_cents: int
    payment_count: int
    appeal_deadline: date | None
    days_remaining: int | None
    deadline_bucket: str
    next_follow_up: date | None
    warnings: list[str]


class QueueSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    eligible_claims: int
    outstanding_amount_cents: int
    overdue: int
    due_today: int
    due_soon: int
    due_later: int
    future: int
    unknown: int
    paid_status_discrepancies: int


class QueueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    as_of: date
    summary: QueueSummaryResponse
    items: list[QueueItemResponse]
    total: int
    offset: int
    limit: int

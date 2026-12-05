"""Response contracts for claim details and history."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class FinancialResponse(ResponseModel):
    expected_amount_cents: int
    recovered_amount_cents: int
    outstanding_amount_cents: int
    overpayment_amount_cents: int
    payment_count: int
    recovery_percentage: Decimal | None


class ClaimDetailResponse(ResponseModel):
    claim_id: int
    account_id: str
    hospital_name: str
    claim_number: str
    patient_ref: str
    payer_name: str | None
    date_of_service: date
    billed_amount_cents: int
    denial_date: date
    denial_received_date: date | None
    denial_reason: str
    source_status: str
    status: str
    next_follow_up: date | None
    source_created_at: datetime
    workflow_updated_at: datetime | None
    created_at: datetime
    updated_at: datetime

    appeal_deadline: date | None
    days_remaining: int | None
    deadline_requires_review: bool
    is_finally_denied: bool
    warnings: list[str]

    financial: FinancialResponse
    activity_count: int
    version_count: int


class ClaimLookupItem(ResponseModel):
    claim_id: int
    account_id: str
    hospital_name: str
    claim_number: str
    payer_name: str | None
    status: str
    expected_amount_cents: int
    recovered_amount_cents: int
    outstanding_amount_cents: int


class PaymentResponse(ResponseModel):
    id: int
    payment_date: date
    amount_cents: int
    reference: str
    import_run_id: int
    created_at: datetime


class ActivityCorrectionResponse(ResponseModel):
    id: int
    previous_values: dict[str, Any]
    corrected_values: dict[str, Any]
    reason: str
    corrected_by: int
    corrected_at: datetime


class ActivityResponse(ResponseModel):
    id: int
    activity_date: date
    activity_type: str
    author_name: str
    note: str
    user_id: int | None
    import_run_id: int | None
    created_at: datetime
    is_imported: bool

    corrections: list[ActivityCorrectionResponse]


class ClaimVersionResponse(ResponseModel):
    id: int
    source_created_at: datetime
    snapshot: dict[str, Any]
    import_run_id: int
    imported_at: datetime
    is_current: bool


T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    offset: int
    limit: int

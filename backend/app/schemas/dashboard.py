"""Recovery analytics response contracts."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class RecoveryTotals(BaseModel):
    claim_count: int
    billed_amount_cents: int
    expected_amount_cents: int
    recovered_amount_cents: int
    outstanding_amount_cents: int
    overpayment_amount_cents: int
    period_recovered_amount_cents: int
    payment_count: int
    period_payment_count: int
    recovery_percentage: Decimal | None


class MonthlyRecovery(BaseModel):
    month: str
    recovered_amount_cents: int
    payment_count: int


class RecoveryGroup(BaseModel):
    key: str
    name: str
    totals: RecoveryTotals


class StatusDistribution(BaseModel):
    status: str
    claim_count: int


class DashboardFilters(BaseModel):
    start_date: date
    end_date: date
    account_id: str | None
    payer_name: str | None


class DashboardResponse(BaseModel):
    as_of: date
    filters: DashboardFilters
    totals: RecoveryTotals
    current_month_recovered_amount_cents: int
    previous_month_recovered_amount_cents: int
    monthly_recovery: list[MonthlyRecovery]
    by_hospital: list[RecoveryGroup]
    by_payer: list[RecoveryGroup]
    status_distribution: list[StatusDistribution]
    hospitals: list[RecoveryGroup]
    payers: list[RecoveryGroup]

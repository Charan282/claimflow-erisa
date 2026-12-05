"""Required source columns for supported datasets."""

from app.core.enums import DatasetType


ACCOUNT_HEADERS = (
    "account_id",
    "hospital_name",
    "city",
    "state",
)

CLAIM_HEADERS = (
    "account_id",
    "claim_number",
    "patient_ref",
    "payer_name",
    "date_of_service",
    "billed_amount",
    "expected_amount",
    "denial_date",
    "denial_received_date",
    "denial_reason",
    "status",
    "next_follow_up",
    "created_at",
)

PAYMENT_HEADERS = (
    "account_id",
    "claim_number",
    "payment_date",
    "amount",
    "reference",
)

ACTIVITY_HEADERS = (
    "account_id",
    "claim_number",
    "activity_date",
    "type",
    "author",
    "note",
)

DATASET_HEADERS = {
    DatasetType.ACCOUNTS: ACCOUNT_HEADERS,
    DatasetType.CLAIMS: CLAIM_HEADERS,
    DatasetType.PAYMENTS: PAYMENT_HEADERS,
    DatasetType.ACTIVITIES: ACTIVITY_HEADERS,
}

"""Import claims while preserving source version history."""

import hashlib
import json

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ClaimStatus
from app.models import Account, Claim, ClaimVersion

from app.services.imports.normalization import (
    normalize_text,
    normalize_date,
    normalize_money_cents,
    normalize_timestamp,
    normalize_choice,
)

from app.services.imports.parser import CSVRow

from app.services.imports.results import (
    RowOutcome,
    RowRejectedError,
    register_issue,
)


CLAIM_STATUSES = tuple(
    status.value for status in ClaimStatus
)


def normalize_claim(
    row: CSVRow,
) -> dict:
    """Normalize a source claim into database-compatible values."""

    values = row.values

    fields = {
        "account_id": normalize_text(
            values.get("account_id"),
            max_length=100,
        ),
        "claim_number": normalize_text(
            values.get("claim_number"),
            max_length=100,
        ),
        "patient_ref": normalize_text(
            values.get("patient_ref"),
            max_length=150,
        ),
        "payer_name": normalize_text(
            values.get("payer_name"),
            required=False,
            max_length=255,
        ),
        "date_of_service": normalize_date(
            values.get("date_of_service"),
        ),
        "billed_amount_cents": normalize_money_cents(
            values.get("billed_amount"),
        ),
        "expected_amount_cents": normalize_money_cents(
            values.get("expected_amount"),
        ),
        "denial_date": normalize_date(
            values.get("denial_date"),
        ),
        "denial_received_date": normalize_date(
            values.get("denial_received_date"),
            required=False,
        ),
        "denial_reason": normalize_text(
            values.get("denial_reason"),
        ),
        "source_status": normalize_choice(
            values.get("status"),
            choices=CLAIM_STATUSES,
        ),
        "next_follow_up": normalize_date(
            values.get("next_follow_up"),
            required=False,
        ),
        "source_created_at": normalize_timestamp(
            values.get("created_at"),
        ),
    }

    receipt = fields["denial_received_date"]

    if receipt is not None:
        try:
            receipt + timedelta(days=180)
        except OverflowError:
            raise RowRejectedError(
                "INVALID_APPEAL_DEADLINE",
                "Denial receipt date exceeds supported range",
            ) from None

    return fields


def build_snapshot(fields: dict) -> dict:
    """Build a JSON-compatible normalized source snapshot."""

    return {
        key: (
            value.isoformat()
            if isinstance(value, (date, datetime))
            else value
        )
        for key, value in fields.items()
    }


def snapshot_hash(snapshot: dict) -> str:
    """Fingerprint normalized source content deterministically."""

    serialized = json.dumps(
        snapshot,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def add_claim_version(
    db: Session,
    *,
    claim: Claim,
    fields: dict,
    snapshot: dict,
    content_hash: str,
    import_run_id: int,
) -> None:
    db.add(
        ClaimVersion(
            claim_id=claim.id,
            source_created_at=fields["source_created_at"],
            snapshot=snapshot,
            content_hash=content_hash,
            import_run_id=import_run_id,
        )
    )


def register_claim_warnings(
    db: Session,
    *,
    row: CSVRow,
    fields: dict,
    import_run_id: int,
) -> None:
    """Record incomplete but usable source information."""

    if fields["payer_name"] is None:
        register_issue(
            db,
            import_run_id=import_run_id,
            row=row,
            code="MISSING_PAYER",
            message="Payer name is missing",
            severity="warning",
        )

    if fields["denial_received_date"] is None:
        register_issue(
            db,
            import_run_id=import_run_id,
            row=row,
            code="UNKNOWN_APPEAL_DEADLINE",
            message="Denial receipt date is missing",
            severity="warning",
        )

    if (
        fields["denial_received_date"] is not None
        and fields["denial_received_date"]
        < fields["denial_date"]
    ):
        register_issue(
            db,
            import_run_id=import_run_id,
            row=row,
            code="INCONSISTENT_DENIAL_DATES",
            message="Denial receipt precedes denial date",
            severity="warning",
        )


def import_claim(
    db: Session,
    *,
    row: CSVRow,
    import_run_id: int,
) -> RowOutcome:
    """Import one claim without destroying source history."""

    fields = normalize_claim(row)

    account = db.get(
        Account,
        fields["account_id"],
    )

    if account is None:
        raise RowRejectedError(
            "UNKNOWN_ACCOUNT",
            "Claim references an unknown hospital account",
        )

    snapshot = build_snapshot(fields)
    content_hash = snapshot_hash(snapshot)

    claim = db.scalar(
        select(Claim).where(
            Claim.account_id == fields["account_id"],
            Claim.claim_number == fields["claim_number"],
        )
    )

    if claim is None:
        claim = Claim(
            **fields,
            status=fields["source_status"],
        )

        db.add(claim)
        db.flush()

        add_claim_version(
            db,
            claim=claim,
            fields=fields,
            snapshot=snapshot,
            content_hash=content_hash,
            import_run_id=import_run_id,
        )

        register_claim_warnings(
            db,
            row=row,
            fields=fields,
            import_run_id=import_run_id,
        )

        db.flush()

        return RowOutcome.INSERTED

    existing_version = db.scalar(
        select(ClaimVersion).where(
            ClaimVersion.claim_id == claim.id,
            ClaimVersion.source_created_at
            == fields["source_created_at"],
        )
    )

    if existing_version is not None:
        if existing_version.content_hash == content_hash:
            return RowOutcome.SKIPPED

        raise RowRejectedError(
            "CLAIM_VERSION_CONFLICT",
            "Different claim content has the same source timestamp",
        )

    add_claim_version(
        db,
        claim=claim,
        fields=fields,
        snapshot=snapshot,
        content_hash=content_hash,
        import_run_id=import_run_id,
    )

    register_claim_warnings(
        db,
        row=row,
        fields=fields,
        import_run_id=import_run_id,
    )

    if (
        fields["source_created_at"]
        < claim.source_created_at
    ):
        db.flush()

        # A new historical version was persisted,
        # but the current claim was not overwritten.
        return RowOutcome.UPDATED

    if (
        fields["source_created_at"]
        == claim.source_created_at
    ):
        raise RowRejectedError(
            "MISSING_CURRENT_VERSION",
            "Current claim version history is inconsistent",
        )

    analyst_controlled = (
        claim.workflow_updated_at is not None
    )

    for key, value in fields.items():
        if key in ("account_id", "claim_number"):
            continue

        if key == "next_follow_up" and analyst_controlled:
            continue

        setattr(claim, key, value)

    if not analyst_controlled:
        claim.status = fields["source_status"]

    elif claim.status != fields["source_status"]:
        register_issue(
            db,
            import_run_id=import_run_id,
            row=row,
            code="SOURCE_WORKFLOW_STATUS_DIFFERENCE",
            message=(
                "New source status differs from analyst workflow status"
            ),
            severity="warning",
        )

    db.flush()

    return RowOutcome.UPDATED

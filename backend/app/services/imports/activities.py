"""Import historical claim communications."""

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ActivityType
from app.models import Activity, Claim

from app.services.imports.normalization import (
    normalize_text,
    normalize_date,
    normalize_choice,
)

from app.services.imports.parser import CSVRow

from app.services.imports.results import (
    RowOutcome,
    RowRejectedError,
)


ACTIVITY_TYPES = tuple(
    activity.value for activity in ActivityType
)


def activity_fingerprint(
    *,
    account_id: str,
    claim_number: str,
    activity_date,
    activity_type: str,
    author_name: str,
    note: str,
) -> str:
    """Fingerprint normalized communication content."""

    payload = {
        "account_id": account_id,
        "claim_number": claim_number,
        "activity_date": activity_date.isoformat(),
        "activity_type": activity_type,
        "author_name": author_name,
        "note": note,
    }

    serialized = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def import_activity(
    db: Session,
    *,
    row: CSVRow,
    import_run_id: int,
) -> RowOutcome:
    """Insert a historical activity or skip its duplicate."""

    values = row.values

    account_id = normalize_text(
        values.get("account_id"),
        max_length=100,
    )

    claim_number = normalize_text(
        values.get("claim_number"),
        max_length=100,
    )

    activity_date = normalize_date(
        values.get("activity_date"),
    )

    activity_type = normalize_choice(
        values.get("type"),
        choices=ACTIVITY_TYPES,
    )

    author_name = normalize_text(
        values.get("author"),
        max_length=150,
    )

    note = normalize_text(
        values.get("note"),
    )

    claim = db.scalar(
        select(Claim).where(
            Claim.account_id == account_id,
            Claim.claim_number == claim_number,
        )
    )

    if claim is None:
        raise RowRejectedError(
            "UNMATCHED_ACTIVITY",
            "Activity references an unknown claim",
        )

    fingerprint = activity_fingerprint(
        account_id=account_id,
        claim_number=claim_number,
        activity_date=activity_date,
        activity_type=activity_type,
        author_name=author_name,
        note=note,
    )

    existing_id = db.scalar(
        select(Activity.id).where(
            Activity.source_fingerprint == fingerprint
        )
    )

    if existing_id is not None:
        return RowOutcome.SKIPPED

    db.add(
        Activity(
            claim_id=claim.id,
            activity_date=activity_date,
            activity_type=activity_type,
            author_name=author_name,
            user_id=None,
            note=note,
            source_fingerprint=fingerprint,
            import_run_id=import_run_id,
        )
    )

    db.flush()

    return RowOutcome.INSERTED

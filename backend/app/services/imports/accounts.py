"""Import hospital account records."""

from sqlalchemy.orm import Session

from app.models import Account

from app.services.imports.normalization import (
    normalize_text,
)

from app.services.imports.parser import CSVRow
from app.services.imports.results import RowOutcome


def import_account(
    db: Session,
    *,
    row: CSVRow,
    import_run_id: int,
) -> RowOutcome:
    """Insert, update, or skip a hospital account."""

    values = row.values

    account_id = normalize_text(
        values.get("account_id"),
        max_length=100,
    )

    fields = {
        "hospital_name": normalize_text(
            values.get("hospital_name"),
            max_length=255,
        ),
        "city": normalize_text(
            values.get("city"),
            max_length=150,
        ),
        "state": normalize_text(
            values.get("state"),
            max_length=100,
        ),
    }

    account = db.get(Account, account_id)

    if account is None:
        db.add(
            Account(
                account_id=account_id,
                **fields,
            )
        )

        db.flush()

        return RowOutcome.INSERTED

    changed = any(
        getattr(account, key) != value
        for key, value in fields.items()
    )

    if not changed:
        return RowOutcome.SKIPPED

    for key, value in fields.items():
        setattr(account, key, value)

    db.flush()

    return RowOutcome.UPDATED

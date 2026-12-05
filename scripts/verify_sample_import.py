"""Verify sample imports in an isolated temporary database."""

import sys
import tempfile

from pathlib import Path
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import create_database_engine
from app.db.types import utc_now

from app.models import (
    Account,
    Activity,
    Claim,
    ClaimVersion,
    ImportIssue,
    ImportRun,
    Payment,
    User,
)

from app.services.imports.accounts import import_account
from app.services.imports.claims import import_claim
from app.services.imports.payments import import_payment
from app.services.imports.activities import import_activity

from app.services.imports.contracts import DATASET_HEADERS
from app.services.imports.parser import parse_csv
from app.services.imports.processor import process_rows


IMPORTERS = {
    "accounts": import_account,
    "claims": import_claim,
    "payments": import_payment,
    "activities": import_activity,
}


def money(cents):
    return f"${Decimal(cents) / 100:,.2f}"


def execute_import(engine, dataset):
    path = ROOT / "data" / f"{dataset}.csv"

    parsed = parse_csv(
        path.read_bytes(),
        required_headers=DATASET_HEADERS[dataset],
    )

    with Session(engine) as db:
        with db.begin():
            run = ImportRun(
                dataset_type=dataset,
                filename=path.name,
                file_hash=parsed.file_hash,
                imported_by=1,
                status="processing",
                total_rows=parsed.total_rows,
            )

            db.add(run)
            db.flush()

            counts = process_rows(
                db,
                run=run,
                parsed=parsed,
                importer=IMPORTERS[dataset],
            )

            issues = db.scalar(
                select(func.count())
                .select_from(ImportIssue)
                .where(ImportIssue.import_run_id == run.id)
            )

            run.status = (
                "completed_with_issues"
                if issues
                else "completed"
            )

            run.completed_at = utc_now()

            print(
                f"{dataset:12} "
                f"total={parsed.total_rows:3} "
                f"inserted={counts.inserted:3} "
                f"updated={counts.updated:3} "
                f"skipped={counts.skipped:3} "
                f"rejected={counts.rejected:3} "
                f"issues={issues:3}"
            )

        return counts


def verify():
    with tempfile.TemporaryDirectory() as directory:
        database_path = Path(directory) / "sample.db"

        engine = create_database_engine(
            f"sqlite:///{database_path}"
        )

        try:
            Base.metadata.create_all(engine)

            with Session(engine) as db:
                db.add(
                    User(
                        email="verification@example.com",
                        full_name="Verification Analyst",
                        password_hash="test-only-placeholder",
                        is_active=True,
                    )
                )

                db.commit()

            print("INITIAL SAMPLE IMPORT")
            print("-" * 80)

            first = {
                dataset: execute_import(engine, dataset)
                for dataset in IMPORTERS
            }

            assert first["accounts"].inserted == 8
            assert first["claims"].inserted == 65

            assert first["payments"].inserted == 13
            assert first["payments"].skipped == 1
            assert first["payments"].rejected == 2

            assert first["activities"].inserted == 135

            print()
            print("RECURRING SAMPLE IMPORT")
            print("-" * 80)

            second = {
                dataset: execute_import(engine, dataset)
                for dataset in IMPORTERS
            }

            assert second["accounts"].skipped == 8
            assert second["claims"].skipped == 65

            assert second["payments"].skipped == 14
            assert second["payments"].rejected == 2

            assert second["activities"].skipped == 135

            assert all(
                result.inserted == 0
                and result.updated == 0
                for result in second.values()
            )

            with Session(engine) as db:
                print()
                print("FINAL DATABASE INVENTORY")
                print("-" * 80)

                expected = {
                    Account: 8,
                    Claim: 65,
                    ClaimVersion: 65,
                    Payment: 13,
                    Activity: 135,
                    ImportRun: 8,
                }

                for model, expected_count in expected.items():
                    actual = db.scalar(
                        select(func.count())
                        .select_from(model)
                    )

                    assert actual == expected_count

                    print(
                        f"{model.__tablename__}: {actual}"
                    )

                recovered = db.scalar(
                    select(
                        func.coalesce(
                            func.sum(Payment.amount_cents),
                            0,
                        )
                    )
                )

                assert recovered == 10_666_324

                print()
                print("FINANCIAL RECONCILIATION")
                print("-" * 80)

                raw_total = 11_184_379
                duplicate = 278_055
                unmatched = 240_000

                difference = (
                    raw_total
                    - duplicate
                    - unmatched
                    - recovered
                )

                assert difference == 0

                print("Raw payments:", money(raw_total))
                print("Duplicate:", money(duplicate))
                print("Unmatched:", money(unmatched))
                print("Recovered:", money(recovered))
                print("Difference:", money(difference))

                print()
                print("IMPORT ISSUE DISTRIBUTION")
                print("-" * 80)

                issues = db.execute(
                    select(
                        ImportIssue.error_code,
                        func.count(),
                    )
                    .group_by(ImportIssue.error_code)
                    .order_by(ImportIssue.error_code)
                ).all()

                for code, total in issues:
                    print(f"{code}: {total}")

                print()
                print("ACTIVITY TYPE DISTRIBUTION")

                activity_types = dict(
                    db.execute(
                        select(
                            Activity.activity_type,
                            func.count(),
                        )
                        .group_by(Activity.activity_type)
                    ).all()
                )

                assert activity_types == {
                    "Call": 111,
                    "Note": 24,
                }

                for activity_type, total in sorted(
                    activity_types.items()
                ):
                    print(f"{activity_type}: {total}")

        finally:
            engine.dispose()

    print()
    print("FULL SAMPLE IMPORT VERIFICATION: PASSED")


if __name__ == "__main__":
    verify()

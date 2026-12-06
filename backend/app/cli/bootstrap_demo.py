"""Initialize the isolated cloud demonstration database."""

import os
from pathlib import Path

from sqlalchemy import func, select

from app.core.enums import DatasetType
from app.db.session import SessionLocal
from app.models import Account, Activity, Claim, Payment, User
from app.services.analysts import create_analyst
from app.services.imports.orchestration import execute_import


DATA_DIR = Path(__file__).resolve().parents[3] / "data"

DATASETS = (
    DatasetType.ACCOUNTS,
    DatasetType.CLAIMS,
    DatasetType.PAYMENTS,
    DatasetType.ACTIVITIES,
)


def bootstrap_demo() -> None:
    email = os.environ["DEMO_ANALYST_EMAIL"].strip().lower()
    password = os.environ["DEMO_ANALYST_PASSWORD"]

    with SessionLocal() as db:
        existing = db.scalar(
            select(User).where(User.email == email)
        )

        analyst_id = existing.id if existing else None

        if existing is not None and not existing.is_active:
            raise RuntimeError("Demo analyst is inactive")

    if analyst_id is None:
        with SessionLocal() as db:
            analyst = create_analyst(
                db,
                email=email,
                full_name="ClaimFlow Demo Analyst",
                password=password,
            )
            analyst_id = analyst.id

        print("Demo analyst created.")

    with SessionLocal() as db:
        counts = {
            model.__tablename__: db.scalar(
                select(func.count()).select_from(model)
            )
            for model in (Account, Claim, Payment, Activity)
        }

    if all(counts.values()):
        print("Existing demonstration data retained.")
        return

    for dataset in DATASETS:
        filename = f"{dataset.value}.csv"

        with SessionLocal() as db:
            result = execute_import(
                db,
                dataset=dataset,
                filename=filename,
                content=(DATA_DIR / filename).read_bytes(),
                analyst_id=analyst_id,
            )

            if result.status not in {
                "completed",
                "completed_with_issues",
            }:
                raise RuntimeError(
                    f"Demo initialization failed: {dataset.value}"
                )

            print(
                f"{dataset.value}: {result.status}; "
                f"inserted={result.inserted_rows}; "
                f"rejected={result.rejected_rows}"
            )

    with SessionLocal() as db:
        for model in (Account, Claim, Payment, Activity):
            count = db.scalar(
                select(func.count()).select_from(model)
            )

            if not count:
                raise RuntimeError(
                    "Demonstration data is incomplete"
                )

            print(f"{model.__tablename__}: {count}")

    print("Demo initialization completed.")


if __name__ == "__main__":
    bootstrap_demo()

"""Compare the migrated SQLite schema with SQLAlchemy metadata."""

import re
import sys
from pathlib import Path

from sqlalchemy import (
    CheckConstraint,
    UniqueConstraint,
    inspect,
    text,
)
from sqlalchemy.engine import make_url

BACKEND_DIR = (
    Path(__file__).resolve().parents[1] / "backend"
)

sys.path.insert(0, str(BACKEND_DIR))

import app.models

from app.core.config import settings
from app.db.base import Base
from app.db.session import create_database_engine
from app.db.types import UTCDateTime


def normalize_sql(value):
    """Normalize whitespace for SQL expression comparison."""

    if value is None:
        return None

    return re.sub(r"\s+", " ", str(value).strip())


def normalize_default(value):
    """Normalize simple SQLite server default expressions."""

    if value is None:
        return None

    value = str(value).strip()

    while value.startswith("(") and value.endswith(")"):
        value = value[1:-1].strip()

    if len(value) >= 2 and value[0] == value[-1]:
        if value[0] in ("'", '"'):
            value = value[1:-1]

    return value


def verify_schema():
    url = make_url(settings.database_url)

    if url.get_backend_name() != "sqlite":
        raise RuntimeError("This verifier requires SQLite")

    database_path = Path(url.database or "")

    if not database_path.is_file():
        raise RuntimeError("Database file does not exist")

    engine = create_database_engine(
        settings.database_url
    )

    errors = []

    totals = {
        "tables": 0,
        "columns": 0,
        "primary_keys": 0,
        "check_constraints": 0,
        "foreign_keys": 0,
        "unique_constraints": 0,
        "indexes": 0,
        "utc_datetime_columns": 0,
    }

    def compare(label, expected, actual):
        if expected != actual:
            errors.append(
                f"{label}\n"
                f"  Expected: {expected}\n"
                f"  Actual:   {actual}"
            )

    try:
        inspector = inspect(engine)

        expected_tables = set(Base.metadata.tables)

        actual_tables = set(
            inspector.get_table_names()
        )

        compare(
            "Database tables",
            expected_tables | {"alembic_version"},
            actual_tables,
        )

        for table_name in sorted(expected_tables):
            if table_name not in actual_tables:
                continue

            table = Base.metadata.tables[table_name]
            initial_errors = len(errors)

            totals["tables"] += 1

            actual_columns = {
                column["name"]: column
                for column in inspector.get_columns(
                    table_name
                )
            }

            compare(
                f"{table_name}: column names",
                set(table.columns.keys()),
                set(actual_columns),
            )

            totals["columns"] += len(actual_columns)

            for column in table.columns:
                actual = actual_columns.get(column.name)

                if actual is None:
                    continue

                label = f"{table_name}.{column.name}"

                expected_type = column.type.compile(
                    dialect=engine.dialect
                )

                actual_type = actual["type"].compile(
                    dialect=engine.dialect
                )

                compare(
                    f"{label}: data type",
                    expected_type.upper(),
                    actual_type.upper(),
                )

                compare(
                    f"{label}: nullability",
                    column.nullable,
                    actual["nullable"],
                )

                expected_default = (
                    column.server_default.arg
                    if column.server_default is not None
                    else None
                )

                compare(
                    f"{label}: server default",
                    normalize_default(expected_default),
                    normalize_default(actual["default"]),
                )

                if isinstance(column.type, UTCDateTime):
                    totals["utc_datetime_columns"] += 1

            actual_pk = inspector.get_pk_constraint(
                table_name
            )

            compare(
                f"{table_name}: primary key name",
                table.primary_key.name,
                actual_pk["name"],
            )

            compare(
                f"{table_name}: primary key columns",
                list(table.primary_key.columns.keys()),
                actual_pk["constrained_columns"],
            )

            if actual_pk["constrained_columns"]:
                totals["primary_keys"] += 1

            expected_checks = {
                constraint.name: normalize_sql(
                    constraint.sqltext
                )
                for constraint in table.constraints
                if isinstance(
                    constraint, CheckConstraint
                )
            }

            actual_checks = {
                constraint["name"]: normalize_sql(
                    constraint["sqltext"]
                )
                for constraint in
                inspector.get_check_constraints(
                    table_name
                )
            }

            compare(
                f"{table_name}: check constraints",
                expected_checks,
                actual_checks,
            )

            totals["check_constraints"] += len(
                actual_checks
            )

            expected_unique = {
                constraint.name: tuple(
                    constraint.columns.keys()
                )
                for constraint in table.constraints
                if isinstance(
                    constraint, UniqueConstraint
                )
            }

            actual_unique = {
                constraint["name"]: tuple(
                    constraint["column_names"]
                )
                for constraint in
                inspector.get_unique_constraints(
                    table_name
                )
            }

            compare(
                f"{table_name}: unique constraints",
                expected_unique,
                actual_unique,
            )

            totals["unique_constraints"] += len(
                actual_unique
            )

            expected_fks = {
                constraint.name: (
                    tuple(constraint.columns.keys()),
                    constraint.referred_table.name,
                    tuple(
                        element.column.name
                        for element in constraint.elements
                    ),
                    constraint.ondelete,
                    constraint.onupdate,
                )
                for constraint in
                table.foreign_key_constraints
            }

            actual_fks = {
                constraint["name"]: (
                    tuple(
                        constraint["constrained_columns"]
                    ),
                    constraint["referred_table"],
                    tuple(
                        constraint["referred_columns"]
                    ),
                    constraint.get(
                        "options", {}
                    ).get("ondelete"),
                    constraint.get(
                        "options", {}
                    ).get("onupdate"),
                )
                for constraint in
                inspector.get_foreign_keys(table_name)
            }

            compare(
                f"{table_name}: foreign keys",
                expected_fks,
                actual_fks,
            )

            totals["foreign_keys"] += len(actual_fks)

            expected_indexes = {
                index.name: (
                    tuple(index.columns.keys()),
                    bool(index.unique),
                )
                for index in table.indexes
            }

            actual_indexes = {
                index["name"]: (
                    tuple(index["column_names"]),
                    bool(index["unique"]),
                )
                for index in inspector.get_indexes(
                    table_name
                )
            }

            compare(
                f"{table_name}: indexes",
                expected_indexes,
                actual_indexes,
            )

            totals["indexes"] += len(actual_indexes)

            status = (
                "PASSED"
                if len(errors) == initial_errors
                else "FAILED"
            )

            print(
                f"{table_name:<24} "
                f"{len(actual_columns):>2} columns "
                f"  {status}"
            )

        with engine.connect() as connection:
            integrity = connection.execute(
                text("PRAGMA integrity_check")
            ).scalar_one()

            foreign_keys = connection.execute(
                text("PRAGMA foreign_keys")
            ).scalar_one()

            violations = connection.execute(
                text("PRAGMA foreign_key_check")
            ).all()

            compare("SQLite integrity", "ok", integrity)

            compare(
                "Foreign key enforcement",
                1,
                foreign_keys,
            )

            compare(
                "Foreign key violations",
                [],
                violations,
            )

        print("\nSchema inventory:")
        print("-" * 50)

        for name, count in totals.items():
            print(f"{name:<26} {count}")

        print("\nSchema differences:", len(errors))

        if errors:
            print("\nDetected differences:")

            for error in errors:
                print("-", error)

            raise SystemExit(1)

        print("\nComprehensive schema verification: PASSED")

    finally:
        engine.dispose()


if __name__ == "__main__":
    verify_schema()

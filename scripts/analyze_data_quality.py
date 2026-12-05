
import csv
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def load_csv(filename):
    with (DATA_DIR / filename).open(
        encoding="utf-8-sig",
        newline="",
    ) as file:
        return [
            {
                key: value.strip()
                for key, value in row.items()
            }
            for row in csv.DictReader(file)
        ]


def claim_key(row):
    return row["account_id"], row["claim_number"]


def print_section(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def parse_amount(value):
    amount = Decimal(value)

    if not amount.is_finite():
        raise ValueError("Non-finite amount")

    return amount


def inspect_dates(rows, columns):
    for column in columns:
        missing = 0
        invalid = 0

        for row in rows:
            value = row[column]

            if not value:
                missing += 1
                continue

            try:
                date.fromisoformat(value)
            except ValueError:
                invalid += 1

        print(
            f"{column}: "
            f"missing={missing}, "
            f"non-ISO or invalid={invalid}"
        )


def inspect_amounts(rows, columns):
    for column in columns:
        invalid = 0
        negative = 0
        zero = 0
        excess_precision = 0

        for row in rows:
            try:
                amount = parse_amount(row[column])

                if amount < 0:
                    negative += 1

                if amount == 0:
                    zero += 1

                if amount != amount.quantize(Decimal("0.01")):
                    excess_precision += 1

            except (InvalidOperation, ValueError):
                invalid += 1

        print(
            f"{column}: "
            f"invalid={invalid}, "
            f"negative={negative}, "
            f"zero={zero}, "
            f"excess_precision={excess_precision}"
        )


def main():
    accounts = load_csv("accounts.csv")
    claims = load_csv("claims.csv")
    payments = load_csv("payments.csv")
    activities = load_csv("activities.csv")

    account_ids = {
        row["account_id"]
        for row in accounts
    }

    claim_keys = {
        claim_key(row)
        for row in claims
    }

    print("CLAIMFLOW - BUSINESS DATA QUALITY REPORT")

    # 1. Claim identity and versioning
    print_section("1. CLAIM IDENTITY AND VERSIONING")

    claim_groups = defaultdict(list)

    for row in claims:
        claim_groups[claim_key(row)].append(row)

    repeated_groups = {
        key: rows
        for key, rows in claim_groups.items()
        if len(rows) > 1
    }

    print(f"Source claim rows: {len(claims)}")
    print(f"Distinct composite claim keys: {len(claim_keys)}")
    print(f"Repeated composite keys: {len(repeated_groups)}")

    for index, rows in enumerate(
        repeated_groups.values(), start=1
    ):
        print(f"\nRepeated claim group {index}")
        print(f"Number of versions: {len(rows)}")

        changed_fields = [
            column
            for column in rows[0]
            if len({row[column] for row in rows}) > 1
        ]

        print("Changed fields:", ", ".join(changed_fields))

    invalid_timestamps = 0

    for row in claims:
        try:
            datetime.fromisoformat(row["created_at"])
        except ValueError:
            invalid_timestamps += 1

    print(
        f"Invalid or non-ISO created_at values: "
        f"{invalid_timestamps}"
    )

    # 2. Referential integrity
    print_section("2. REFERENTIAL INTEGRITY")

    for name, rows in [
        ("Claims", claims),
        ("Payments", payments),
        ("Activities", activities),
    ]:
        unknown_accounts = sum(
            row["account_id"] not in account_ids
            for row in rows
        )

        print(
            f"{name} with unknown accounts: "
            f"{unknown_accounts}"
        )

    for name, rows in [
        ("Payments", payments),
        ("Activities", activities),
    ]:
        unknown_claims = sum(
            claim_key(row) not in claim_keys
            for row in rows
        )

        print(
            f"{name} with unknown claims: "
            f"{unknown_claims}"
        )

    # 3. Payment duplication
    print_section("3. PAYMENT DUPLICATION")

    payment_rows = Counter(
        tuple(sorted(row.items()))
        for row in payments
    )

    references = Counter(
        row["reference"]
        for row in payments
    )

    distinct_payments = [
        dict(row)
        for row in payment_rows
    ]

    print(f"Source payment rows: {len(payments)}")
    print(f"Distinct payment rows: {len(distinct_payments)}")

    print(
        "Repeated payment references:",
        sum(count > 1 for count in references.values()),
    )

    try:
        raw_total = sum(
            (parse_amount(row["amount"]) for row in payments),
            Decimal("0.00"),
        )

        deduplicated_total = sum(
            (
                parse_amount(row["amount"])
                for row in distinct_payments
            ),
            Decimal("0.00"),
        )

        print(f"Raw payment total: ${raw_total:,.2f}")

        print(
            f"Exact-row deduplicated total: "
            f"${deduplicated_total:,.2f}"
        )

        print(
            f"Duplicate-related difference: "
            f"${raw_total - deduplicated_total:,.2f}"
        )

    except (InvalidOperation, ValueError):
        print("Unable to calculate totals: invalid amounts.")

    # 4. Business categories
    print_section("4. BUSINESS CATEGORIES")

    print("Source claim status distribution:")

    for status, count in sorted(
        Counter(row["status"] for row in claims).items()
    ):
        print(f"  {status}: {count}")

    print("\nActivity type distribution:")

    for activity_type, count in sorted(
        Counter(row["type"] for row in activities).items()
    ):
        print(f"  {activity_type}: {count}")

    # 5. Date validation
    print_section("5. DATE VALIDATION")

    print("Claims:")

    inspect_dates(
        claims,
        [
            "date_of_service",
            "denial_date",
            "denial_received_date",
            "next_follow_up",
        ],
    )

    print("\nPayments:")
    inspect_dates(payments, ["payment_date"])

    print("\nActivities:")
    inspect_dates(activities, ["activity_date"])

    # 6. Monetary validation
    print_section("6. MONETARY VALIDATION")

    print("Claims:")

    inspect_amounts(
        claims,
        ["billed_amount", "expected_amount"],
    )

    print("\nPayments:")
    inspect_amounts(payments, ["amount"])

    print_section("DATA QUALITY ANALYSIS COMPLETE")


if __name__ == "__main__":
    main()

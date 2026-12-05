
import csv
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

DATE_FORMATS = [
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%Y/%m/%d",
    "%m-%d-%Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%m/%d/%y",
]

MONEY_PATTERN = re.compile(
    r"^-?\$?(?:\d+|\d{1,3}(?:,\d{3})+)"
    r"(?:\.\d{1,2})?$"
)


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


def identify_date_format(value):
    if not value:
        return "EMPTY"

    for date_format in DATE_FORMATS:
        try:
            datetime.strptime(value, date_format)
            return date_format
        except ValueError:
            continue

    return "UNRECOGNIZED"


def normalize_amount(value):
    value = value.strip()

    if not MONEY_PATTERN.fullmatch(value):
        raise ValueError("Unsupported monetary format")

    cleaned = value.replace("$", "").replace(",", "")
    amount = Decimal(cleaned)

    if not amount.is_finite():
        raise ValueError("Non-finite amount")

    return amount


def inspect_date_formats(rows, columns):
    for column in columns:
        formats = Counter(
            identify_date_format(row[column])
            for row in rows
        )

        print(f"\n{column}:")

        for date_format, count in formats.items():
            print(f"  {date_format}: {count}")

        ambiguous_count = 0

        for row in rows:
            value = row[column]

            try:
                us_date = datetime.strptime(
                    value, "%m/%d/%Y"
                )
                other_date = datetime.strptime(
                    value, "%d/%m/%Y"
                )

                if us_date != other_date:
                    ambiguous_count += 1

            except ValueError:
                continue

        print(
            f"  Ambiguous slash dates: "
            f"{ambiguous_count}"
        )


def inspect_money_formats(rows, columns):
    for column in columns:
        print(f"\n{column}:")

        invalid_values = Counter()
        normalized_count = 0
        currency_symbols = 0
        comma_separators = 0

        for row in rows:
            value = row[column]

            if "$" in value:
                currency_symbols += 1

            if "," in value:
                comma_separators += 1

            try:
                normalize_amount(value)
                normalized_count += 1

            except (InvalidOperation, ValueError):
                # Display format patterns, not raw values.
                pattern = re.sub(r"\d", "9", value)
                pattern = re.sub(r"[^9$,.+\-\s]", "X", pattern)
                invalid_values[pattern] += 1

        print(f"  Currency symbols: {currency_symbols}")
        print(f"  Comma separators: {comma_separators}")
        print(f"  Successfully normalized: {normalized_count}")
        print(f"  Unrecognized: {sum(invalid_values.values())}")

        for pattern, count in invalid_values.items():
            print(f"  Unsupported pattern: {pattern!r} ({count})")


def inspect_payments(payments, claims):
    claim_keys = {
        (row["account_id"], row["claim_number"])
        for row in claims
    }

    distinct_payments = [
        dict(row)
        for row in {
            tuple(sorted(row.items()))
            for row in payments
        }
    ]

    def calculate_total(rows):
        total = Decimal("0.00")
        invalid = 0

        for row in rows:
            try:
                total += normalize_amount(row["amount"])
            except (InvalidOperation, ValueError):
                invalid += 1

        return total, invalid

    raw_total, raw_invalid = calculate_total(payments)

    unique_total, unique_invalid = calculate_total(
        distinct_payments
    )

    matched = [
        row for row in distinct_payments
        if (row["account_id"], row["claim_number"])
        in claim_keys
    ]

    unmatched = [
        row for row in distinct_payments
        if (row["account_id"], row["claim_number"])
        not in claim_keys
    ]

    matched_total, matched_invalid = calculate_total(matched)
    unmatched_total, unmatched_invalid = calculate_total(unmatched)

    print("\nPAYMENT RECONCILIATION")
    print("-" * 65)

    print(f"Raw payment rows: {len(payments)}")
    print(f"Distinct payment rows: {len(distinct_payments)}")
    print(f"Matched distinct rows: {len(matched)}")
    print(f"Unmatched distinct rows: {len(unmatched)}")

    print(f"Parseable raw total: ${raw_total:,.2f}")
    print(f"Parseable deduplicated total: ${unique_total:,.2f}")
    print(f"Parseable duplicate difference: ${raw_total - unique_total:,.2f}")

    print(f"Parseable matched total: ${matched_total:,.2f}")
    print(f"Parseable unmatched total: ${unmatched_total:,.2f}")

    print(f"Invalid raw amounts: {raw_invalid}")
    print(f"Invalid distinct amounts: {unique_invalid}")
    print(f"Invalid matched amounts: {matched_invalid}")
    print(f"Invalid unmatched amounts: {unmatched_invalid}")

    print(
        "Reconciliation difference: "
        f"${unique_total - matched_total - unmatched_total:,.2f}"
    )


def main():
    claims = load_csv("claims.csv")
    payments = load_csv("payments.csv")
    activities = load_csv("activities.csv")

    print("CLAIMFLOW - DIRTY VALUE INSPECTION")

    print("\nCLAIM DATE FORMATS")

    inspect_date_formats(
        claims,
        [
            "date_of_service",
            "denial_date",
            "denial_received_date",
            "next_follow_up",
        ],
    )

    print("\nPAYMENT DATE FORMATS")
    inspect_date_formats(payments, ["payment_date"])

    print("\nACTIVITY DATE FORMATS")
    inspect_date_formats(activities, ["activity_date"])

    print("\nCLAIM MONETARY FORMATS")

    inspect_money_formats(
        claims,
        ["billed_amount", "expected_amount"],
    )

    print("\nPAYMENT MONETARY FORMATS")
    inspect_money_formats(payments, ["amount"])

    inspect_payments(payments, claims)

    print("\nINSPECTION COMPLETE")


if __name__ == "__main__":
    main()

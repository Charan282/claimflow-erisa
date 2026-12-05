"""Regression coverage for unfamiliar hospital CSV data."""

from datetime import date, datetime, UTC

import pytest

from app.services.imports.normalization import (
    NormalizationError,
    normalize_date,
    normalize_money_cents,
    normalize_text,
    normalize_timestamp,
)

from app.services.imports.parser import (
    CSVParseError,
    parse_csv,
)


def test_reordered_columns():
    result = parse_csv(
        b"state,city,account_id,hospital_name\n"
        b"TX,Plano,000042,Example Hospital\n",
        required_headers=(
            "account_id",
            "hospital_name",
            "city",
            "state",
        ),
    )

    assert result.total_rows == 1
    assert result.rows[0].values["account_id"] == "000042"
    assert result.rows[0].values["state"] == "TX"


def test_quoted_hospital_name():
    result = parse_csv(
        b'id,name\n001,"Hospital, Regional Campus"\n',
        required_headers=("id", "name"),
    )

    assert result.rows[0].values["name"] == (
        "Hospital, Regional Campus"
    )


def test_unicode_hospital_name():
    content = "id,name\n001,Clínica Regional\n".encode(
        "utf-8"
    )

    result = parse_csv(
        content,
        required_headers=("id", "name"),
    )

    assert result.rows[0].values["name"] == (
        "Clínica Regional"
    )


def test_duplicate_normalized_headers():
    with pytest.raises(CSVParseError):
        parse_csv(
            b"id, ID ,amount\n001,002,100\n",
            required_headers=("id", "amount"),
        )


def test_invalid_utf8():
    with pytest.raises(CSVParseError):
        parse_csv(
            b"id,name\n001,\xff\n",
            required_headers=("id", "name"),
        )


def test_mixed_valid_and_invalid_rows():
    result = parse_csv(
        b"id,amount\n"
        b"001,100\n"
        b"002\n"
        b"003,300\n",
        required_headers=("id", "amount"),
    )

    assert result.total_rows == 3
    assert len(result.rows) == 2
    assert len(result.issues) == 1
    assert result.issues[0].row_number == 3


def test_identifier_preserves_leading_zeros():
    assert normalize_text(" 000001 ") == "000001"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("$1,234,567.89", 123456789),
        ("0.01", 1),
        ("1000000", 100000000),
        ("92233720368547758.07", 9223372036854775807),
    ],
)
def test_exact_money_conversion(source, expected):
    assert normalize_money_cents(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "92233720368547758.08",
        "1e6",
        "NaN",
        "Infinity",
        "$1,00.00",
        "100.001",
    ],
)
def test_invalid_financial_values(source):
    with pytest.raises(NormalizationError):
        normalize_money_cents(source)


def test_leap_year_date():
    assert normalize_date("02/29/2028") == date(
        2028, 2, 29
    )


def test_invalid_leap_year_date():
    with pytest.raises(NormalizationError):
        normalize_date("02/29/2027")


def test_equivalent_source_timestamps():
    first = normalize_timestamp(
        "2026-12-05T12:00:00-08:00"
    )

    second = normalize_timestamp(
        "2026-12-05T20:00:00Z"
    )

    assert first == second
    assert first == datetime(
        2026, 12, 5, 20, 0, tzinfo=UTC
    )

"""Tests for CSV parsing and source normalization."""

import hashlib
from datetime import UTC, date, datetime

import pytest

from app.services.imports.normalization import (
    NormalizationError,
    normalize_text,
    normalize_date,
    normalize_money_cents,
    normalize_timestamp,
    normalize_choice,
)

from app.services.imports.parser import (
    CSVParseError,
    parse_csv,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("100", 10000),
        ("100.5", 10050),
        ("100.50", 10050),
        ("$2,780.55", 278055),
        ("1,250.00", 125000),
        ("  $100.25  ", 10025),
        ("0", 0),
        ("0.01", 1),
        ("999,999.99", 99999999),
    ],
)
def test_money_normalization(raw, expected):
    assert normalize_money_cents(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "-100",
        "100.999",
        "12,34.56",
        "NaN",
        "Infinity",
        "1e5",
        "USD 100",
        "$",
        "",
        "999999999999999999999999999",
    ],
)
def test_invalid_money(raw):
    with pytest.raises(NormalizationError):
        normalize_money_cents(raw)


def test_positive_payment_requirement():
    with pytest.raises(NormalizationError):
        normalize_money_cents(
            "0",
            allow_zero=False,
        )


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2026-12-05", date(2026, 12, 5)),
        ("12/05/2026", date(2026, 12, 5)),
        ("1/2/2026", date(2026, 1, 2)),
        ("02/29/2024", date(2024, 2, 29)),
        (" 2026-01-01 ", date(2026, 1, 1)),
    ],
)
def test_date_normalization(raw, expected):
    assert normalize_date(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "02/30/2026",
        "02/29/2025",
        "2026-13-01",
        "31/12/2026",
        "2026/12/05",
        "2026-12-05T10:00:00",
        "",
    ],
)
def test_invalid_date(raw):
    with pytest.raises(NormalizationError):
        normalize_date(raw)


@pytest.mark.parametrize(
    "raw",
    [None, "", "   "],
)
def test_optional_values(raw):
    assert normalize_text(
        raw, required=False
    ) is None

    assert normalize_date(
        raw, required=False
    ) is None

    assert normalize_money_cents(
        raw, required=False
    ) is None


def test_identifier_preservation():
    assert normalize_text(
        "  000123  "
    ) == "000123"


def test_text_length_limit():
    with pytest.raises(NormalizationError):
        normalize_text(
            "123456",
            max_length=5,
        )


def test_canonical_status():
    assert normalize_choice(
        " appealed ",
        choices=("New", "Appealed"),
    ) == "Appealed"


def test_unknown_status():
    with pytest.raises(NormalizationError):
        normalize_choice(
            "Unknown",
            choices=("New", "Appealed"),
        )


@pytest.mark.parametrize(
    "raw",
    [
        "2026-12-05T12:00:00Z",
        "2026-12-05T07:00:00-05:00",
        "2026-12-05 12:00:00",
    ],
)
def test_timestamp_normalization(raw):
    assert normalize_timestamp(raw) == datetime(
        2026, 12, 5, 12, 0,
        tzinfo=UTC,
    )


@pytest.mark.parametrize(
    "raw",
    [
        "2026-12-05",
        "invalid",
        "",
    ],
)
def test_invalid_timestamp(raw):
    with pytest.raises(NormalizationError):
        normalize_timestamp(raw)


def test_csv_parser():
    content = (
        b'claim_number,amount\n'
        b'0001,"$1,250.00"\n'
    )

    result = parse_csv(
        content,
        required_headers=(
            "claim_number",
            "amount",
        ),
    )

    assert result.total_rows == 1
    assert len(result.rows) == 1
    assert not result.issues

    assert result.rows[0].row_number == 2

    assert result.rows[0].values == {
        "claim_number": "0001",
        "amount": "$1,250.00",
    }

    assert result.file_hash == (
        hashlib.sha256(content).hexdigest()
    )


def test_bom_and_header_normalization():
    result = parse_csv(
        b"\xef\xbb\xbf Amount , ID \n100,001\n",
        required_headers=("id", "amount"),
    )

    assert result.headers == ("amount", "id")

    assert result.rows[0].values["id"] == "001"


def test_extra_columns_accepted():
    result = parse_csv(
        b"id,amount,extra\n1,100,value\n",
        required_headers=("id", "amount"),
    )

    assert result.total_rows == 1


def test_incorrect_column_count():
    result = parse_csv(
        b"id,amount\n1,100\n2\n3,300,extra\n",
        required_headers=("id", "amount"),
    )

    assert result.total_rows == 3
    assert len(result.rows) == 1
    assert len(result.issues) == 2

    assert result.issues[0].row_number == 3
    assert result.issues[1].row_number == 4


def test_blank_rows_ignored():
    result = parse_csv(
        b"id,amount\n\n1,100\n , \n2,200\n",
        required_headers=("id", "amount"),
    )

    assert result.total_rows == 2

    assert [
        row.row_number for row in result.rows
    ] == [3, 5]


def test_multiline_quoted_field():
    result = parse_csv(
        b'id,note\n1,"first\nsecond"\n2,third\n',
        required_headers=("id", "note"),
    )

    assert result.total_rows == 2

    assert result.rows[0].values["note"] == (
        "first\nsecond"
    )

    assert result.rows[1].row_number == 4


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"id,id\n1,2\n",
        b"id,\n1,2\n",
        b"wrong,amount\n1,100\n",
        b"id,amount\n1,\xff\n",
        b"id,amount\n1,\x00\n",
        b'id,amount\n1,"unclosed\n',
    ],
)
def test_invalid_csv(content):
    with pytest.raises(CSVParseError):
        parse_csv(
            content,
            required_headers=("id", "amount"),
        )


def test_file_size_limit(monkeypatch):
    monkeypatch.setattr(
        "app.services.imports.parser.MAX_FILE_BYTES",
        10,
    )

    with pytest.raises(CSVParseError):
        parse_csv(
            b"id,amount\n1,100\n",
            required_headers=("id", "amount"),
        )


def test_row_count_limit(monkeypatch):
    monkeypatch.setattr(
        "app.services.imports.parser.MAX_DATA_ROWS",
        1,
    )

    with pytest.raises(CSVParseError):
        parse_csv(
            b"id,amount\n1,100\n2,200\n",
            required_headers=("id", "amount"),
        )


def test_sensitive_row_repr():
    result = parse_csv(
        b"id,note\n1,sensitive-note\n",
        required_headers=("id", "note"),
    )

    assert "sensitive-note" not in repr(result)
    assert "sensitive-note" not in repr(result.rows[0])

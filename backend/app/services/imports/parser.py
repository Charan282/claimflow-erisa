"""Bounded CSV parsing for hospital data imports."""

import csv
import hashlib
import io

from dataclasses import dataclass, field


MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_DATA_ROWS = 100_000


class CSVParseError(ValueError):
    """A CSV file cannot be processed safely."""


@dataclass(frozen=True)
class CSVRow:
    row_number: int
    values: dict[str, str] = field(repr=False)


@dataclass(frozen=True)
class CSVRowIssue:
    row_number: int
    error_code: str
    message: str


@dataclass(frozen=True)
class ParsedCSV:
    file_hash: str
    headers: tuple[str, ...]
    rows: tuple[CSVRow, ...] = field(repr=False)
    issues: tuple[CSVRowIssue, ...]
    total_rows: int


def parse_csv(
    content: bytes,
    *,
    required_headers: tuple[str, ...],
) -> ParsedCSV:
    """Parse CSV bytes without logging source records."""

    if not isinstance(content, bytes):
        raise CSVParseError(
            "Expected CSV file bytes"
        )

    if not content:
        raise CSVParseError(
            "CSV file is empty"
        )

    if len(content) > MAX_FILE_BYTES:
        raise CSVParseError(
            "CSV file exceeds the permitted size"
        )

    try:
        decoded = content.decode("utf-8-sig")

    except UnicodeDecodeError:
        raise CSVParseError(
            "CSV file must use UTF-8 encoding"
        ) from None

    if "\x00" in decoded:
        raise CSVParseError(
            "CSV file contains invalid characters"
        )

    reader = csv.reader(
        io.StringIO(decoded, newline=""),
        strict=True,
    )

    rows: list[CSVRow] = []
    issues: list[CSVRowIssue] = []

    total_rows = 0

    try:
        raw_headers = next(reader, None)

        if not raw_headers:
            raise CSVParseError(
                "CSV header is missing"
            )

        headers = tuple(
            header.strip().casefold()
            for header in raw_headers
        )

        if any(not header for header in headers):
            raise CSVParseError(
                "CSV contains an empty column name"
            )

        if len(headers) != len(set(headers)):
            raise CSVParseError(
                "CSV contains duplicate column names"
            )

        missing = set(required_headers) - set(headers)

        if missing:
            raise CSVParseError(
                "CSV is missing required columns: "
                + ", ".join(sorted(missing))
            )

        while True:
            row_number = reader.line_num + 1

            raw_row = next(reader, None)

            if raw_row is None:
                break

            if not raw_row or all(
                not value.strip()
                for value in raw_row
            ):
                continue

            total_rows += 1

            if total_rows > MAX_DATA_ROWS:
                raise CSVParseError(
                    "CSV exceeds the permitted row count"
                )

            if len(raw_row) != len(headers):
                issues.append(
                    CSVRowIssue(
                        row_number=row_number,
                        error_code="INVALID_COLUMN_COUNT",
                        message=(
                            "Row does not match the "
                            "CSV header column count"
                        ),
                    )
                )

                continue

            rows.append(
                CSVRow(
                    row_number=row_number,
                    values=dict(zip(headers, raw_row)),
                )
            )

    except csv.Error:
        raise CSVParseError(
            "CSV contains malformed syntax"
        ) from None

    return ParsedCSV(
        file_hash=hashlib.sha256(content).hexdigest(),
        headers=headers,
        rows=tuple(rows),
        issues=tuple(issues),
        total_rows=total_rows,
    )

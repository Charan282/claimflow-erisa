"""Shared normalization utilities for hospital CSV imports."""

import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation


class NormalizationError(ValueError):
    """A source value cannot be normalized safely."""


_MONEY_PATTERN = re.compile(
    r"\$?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)"
    r"(?:\.[0-9]{1,2})?"
)

_ISO_DATE_PATTERN = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
)

_US_DATE_PATTERN = re.compile(
    r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}"
)

MAX_AMOUNT_CENTS = 9_223_372_036_854_775_807


def normalize_text(
    value: str | None,
    *,
    required: bool = True,
    max_length: int | None = None,
) -> str | None:
    """Trim text without changing meaningful content."""

    if value is None:
        if required:
            raise NormalizationError(
                "Required text is missing"
            )

        return None

    if not isinstance(value, str):
        raise NormalizationError(
            "Expected a text value"
        )

    normalized = value.strip()

    if not normalized:
        if required:
            raise NormalizationError(
                "Required text is empty"
            )

        return None

    if "\x00" in normalized:
        raise NormalizationError(
            "Text contains an invalid character"
        )

    if (
        max_length is not None
        and len(normalized) > max_length
    ):
        raise NormalizationError(
            "Text exceeds maximum permitted length"
        )

    return normalized


def normalize_date(
    value: str | None,
    *,
    required: bool = True,
) -> date | None:
    """Accept ISO dates and US month/day/year dates."""

    normalized = normalize_text(
        value,
        required=required,
    )

    if normalized is None:
        return None

    try:
        if _ISO_DATE_PATTERN.fullmatch(normalized):
            return date.fromisoformat(normalized)

        if _US_DATE_PATTERN.fullmatch(normalized):
            return datetime.strptime(
                normalized,
                "%m/%d/%Y",
            ).date()

    except ValueError:
        raise NormalizationError(
            "Invalid calendar date"
        ) from None

    raise NormalizationError(
        "Unsupported date format"
    )


def normalize_money_cents(
    value: str | None,
    *,
    required: bool = True,
    allow_zero: bool = True,
) -> int | None:
    """Convert nonnegative USD amounts into integer cents."""

    normalized = normalize_text(
        value,
        required=required,
        max_length=64,
    )

    if normalized is None:
        return None

    if not _MONEY_PATTERN.fullmatch(normalized):
        raise NormalizationError(
            "Invalid monetary amount"
        )

    cleaned = normalized.replace(
        "$", ""
    ).replace(",", "")

    try:
        amount = Decimal(cleaned)
        cents = int(amount * 100)

    except (InvalidOperation, ValueError, OverflowError):
        raise NormalizationError(
            "Invalid monetary amount"
        ) from None

    if cents > MAX_AMOUNT_CENTS:
        raise NormalizationError(
            "Monetary amount exceeds supported range"
        )

    if not allow_zero and cents == 0:
        raise NormalizationError(
            "Monetary amount must be positive"
        )

    return cents


def normalize_timestamp(
    value: str | None,
) -> datetime:
    """Normalize an ISO timestamp to UTC."""

    normalized = normalize_text(value)

    if "T" not in normalized and " " not in normalized:
        raise NormalizationError(
            "Timestamp must include a time"
        )

    try:
        timestamp = datetime.fromisoformat(
            normalized.replace("Z", "+00:00")
        )

    except ValueError:
        raise NormalizationError(
            "Invalid source timestamp"
        ) from None

    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)

    return timestamp.astimezone(UTC)


def normalize_choice(
    value: str | None,
    *,
    choices: tuple[str, ...],
) -> str:
    """Resolve case-insensitive values to canonical choices."""

    normalized = normalize_text(value)

    for choice in choices:
        if normalized.casefold() == choice.casefold():
            return choice

    raise NormalizationError(
        "Unsupported source value"
    )

from types import SimpleNamespace

from app.services.ai_context import monthly_trend_context


def month(name, cents):
    return SimpleNamespace(
        month=name,
        recovered_amount_cents=cents,
    )


def test_multiple_recovery_months():
    result = monthly_trend_context([
        month("2026-10", 570450),
        month("2026-11", 10095874),
        month("2026-12", 0),
    ])

    assert result["months_with_recovery_count"] == 2
    assert result["months_without_recovery_count"] == 1
    assert result["selected_period_total"] == "106663.24"
    assert result["only_one_month_with_recovery"] is False


def test_peak_month_calculation():
    result = monthly_trend_context([
        month("2026-10", 570450),
        month("2026-11", 10095874),
    ])

    assert result["peak_recovery_month"] == "2026-11"
    assert result["peak_month_recovered"] == "100958.74"
    assert result["peak_month_share_percentage"] == "94.65"


def test_recovery_outside_peak_month():
    result = monthly_trend_context([
        month("2026-10", 570450),
        month("2026-11", 10095874),
    ])

    assert result["recovery_outside_peak_month"] == "5704.50"


def test_single_recovery_month():
    result = monthly_trend_context([
        month("2026-11", 100000),
        month("2026-12", 0),
    ])

    assert result["only_one_month_with_recovery"] is True
    assert result["peak_month_share_percentage"] == "100.00"
    assert result["recovery_outside_peak_month"] == "0.00"


def test_zero_recovery():
    result = monthly_trend_context([
        month("2026-11", 0),
        month("2026-12", 0),
    ])

    assert result["peak_recovery_month"] is None
    assert result["months_with_recovery_count"] == 0
    assert result["peak_month_share_percentage"] is None
    assert result["only_one_month_with_recovery"] is False


def test_empty_reporting_period():
    result = monthly_trend_context([])

    assert result["reporting_month_count"] == 0
    assert result["selected_period_total"] == "0.00"
    assert result["peak_recovery_month"] is None


def test_trend_facts_cover_more_than_24_months():
    months = [
        month(f"{2023 + i // 12}-{i % 12 + 1:02d}", 0)
        for i in range(36)
    ]

    months[0].recovered_amount_cents = 100000
    months[-1].recovered_amount_cents = 200000

    result = monthly_trend_context(months)

    assert result["reporting_month_count"] == 36
    assert result["months_with_recovery_count"] == 2
    assert result["selected_period_total"] == "3000.00"
    assert result["recovery_outside_peak_month"] == "1000.00"
    assert result["only_one_month_with_recovery"] is False

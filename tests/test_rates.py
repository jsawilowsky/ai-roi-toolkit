import datetime as dt

import pandas as pd
import pytest

from ai_roi_toolkit.audit import rates


def inv(rows):
    base = {
        "invoice_id": "i",
        "vendor": "V",
        "channel": "wrapper",
        "department": "D",
        "underlying_model": "mid",
        "period": "2026-10",
        "amount_usd": 0.0,
        "input_tokens": 1_000_000,
        "output_tokens": 0,
    }
    return pd.DataFrame([dict(base, **r) for r in rows])


TODAY = dt.date(2026, 12, 1)


def test_markup_and_excess(pricing, thresholds):
    r = rates.analyze(inv([{"amount_usd": 24.0}]), pricing, thresholds, today=TODAY)
    row = r.tables["by_vendor"].iloc[0]
    assert row["list_cost"] == pytest.approx(3.0)
    assert row["markup"] == pytest.approx(8.0)
    assert row["excess_monthly"] == pytest.approx(24 - 1.3 * 3)
    f = r.findings[0]
    assert f.severity == "red" and f.impact_type == "opportunity"


def test_fair_markup_no_finding(pricing, thresholds):
    r = rates.analyze(inv([{"amount_usd": 3.6}]), pricing, thresholds, today=TODAY)
    assert r.metrics["excess_monthly"] == 0
    assert r.findings == []


def test_monthly_average_over_periods(pricing, thresholds):
    df = inv([{"amount_usd": 30.0, "period": "2026-09"}, {"amount_usd": 30.0, "period": "2026-10"}])
    r = rates.analyze(df, pricing, thresholds, today=TODAY)
    assert r.metrics["months_observed"] == 2
    assert r.metrics["spend_monthly"] == pytest.approx(30.0)
    assert r.metrics["excess_monthly"] == pytest.approx((60 - 1.3 * 6) / 2)


@pytest.mark.parametrize(
    "row,reason",
    [
        ({"underlying_model": None}, "underlying model not disclosed"),
        ({"input_tokens": None}, "no token usage reported"),
        ({"underlying_model": "secret-model"}, "model not in pricing.yaml"),
        ({"input_tokens": 0, "output_tokens": 0}, "zero reported usage"),
    ],
)
def test_unverifiable(pricing, thresholds, row, reason):
    r = rates.analyze(inv([dict({"amount_usd": 100.0}, **row)]), pricing, thresholds, today=TODAY)
    assert r.metrics["unverifiable_monthly"] == 100
    assert r.tables["unverifiable"]["unverifiable_reason"].iloc[0] == reason
    assert r.findings[0].kind == "rate_unverifiable"
    assert r.findings[0].monthly_impact_usd == 0


def test_stale_pricing_note(pricing, thresholds):
    r = rates.analyze(inv([{"amount_usd": 3}]), pricing, thresholds, today=dt.date(2027, 6, 1))
    assert r.metrics["pricing_stale"]
    assert any("stale" in n for n in r.notes)


def test_empty(pricing, thresholds):
    r = rates.analyze(inv([{}]).iloc[0:0], pricing, thresholds, today=TODAY)
    assert r.skipped

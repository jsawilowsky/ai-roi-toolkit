import pandas as pd
import pytest
from pydantic import ValidationError

from ai_roi_toolkit.audit import seats
from ai_roi_toolkit.config import SeatConfig, SeatTiers, Thresholds


def frame(rows):
    base = {
        "user_id": "u",
        "department": "D",
        "product": "P",
        "seat_cost_monthly": 30.0,
        "last_active_date": "2026-10-01",
        "active_days_30d": 0,
        "prompts_30d": 0,
    }
    return pd.DataFrame([dict(base, **r) for r in rows])


def test_tier_boundaries():
    days = pd.Series([0, 1, 4, 5, 14, 15, 30])
    got = list(seats.classify(days, SeatConfig()))
    assert got == ["inactive", "light", "light", "regular", "regular", "power", "power"]


def test_custom_tiers():
    cfg = SeatConfig(tiers=SeatTiers(light_min=2, regular_min=10, power_min=20))
    got = list(seats.classify(pd.Series([1, 2, 10, 20]), cfg))
    assert got == ["inactive", "light", "regular", "power"]


def test_invalid_tiers_rejected():
    with pytest.raises(ValidationError):
        SeatTiers(light_min=5, regular_min=5, power_min=15)


def test_idle_cost_and_reclaim(thresholds):
    df = frame(
        [
            {"user_id": "a", "active_days_30d": 0, "seat_cost_monthly": 30},
            {"user_id": "b", "active_days_30d": 3, "seat_cost_monthly": 30},
            {"user_id": "c", "active_days_30d": 20, "seat_cost_monthly": 60},
        ]
    )
    r = seats.analyze(df, thresholds)
    assert r.metrics["paid_seats"] == 3
    assert r.metrics["active_seats"] == 2
    assert r.metrics["idle_cost_monthly"] == 30
    assert r.metrics["seats_to_reclaim"] == 1
    assert r.metrics["monthly_seat_spend"] == 120

    th = Thresholds(seats=SeatConfig(reclaim_tiers=["inactive", "light"]))
    r2 = seats.analyze(df, th)
    assert r2.metrics["idle_cost_monthly"] == 60
    assert r2.metrics["seats_to_reclaim"] == 2


def test_unassigned_seat_is_inactive(thresholds):
    df = frame([{"user_id": "", "department": "", "active_days_30d": 10}])
    r = seats.analyze(df, thresholds)
    assert r.metrics["unassigned_seats"] == 1
    assert r.metrics["inactive_seats"] == 1
    assert r.metrics["idle_cost_monthly"] == 30


def test_zero_seats(thresholds):
    r = seats.analyze(frame([{}]).iloc[0:0], thresholds)
    assert r.skipped
    assert r.metrics["paid_seats"] == 0
    assert r.findings == []


def test_bad_rows_dropped_with_note(thresholds):
    df = frame([{"active_days_30d": 45}, {"active_days_30d": 2}, {"seat_cost_monthly": "abc"}])
    r = seats.analyze(df, thresholds)
    assert r.metrics["paid_seats"] == 1
    assert any("active_days_30d" in n for n in r.notes)
    assert any("seat_cost_monthly" in n for n in r.notes)


def test_findings_per_product_and_hotspot_not_double_counted(thresholds):
    rows = [
        {
            "product": "X",
            "department": "Legal",
            "user_id": f"l{i}",
            "active_days_30d": 0 if i < 5 else 10,
        }
        for i in range(10)
    ]
    rows += [
        {"product": "X", "department": "Eng", "user_id": f"e{i}", "active_days_30d": 10}
        for i in range(10)
    ]
    r = seats.analyze(frame(rows), thresholds)
    counted = [f for f in r.findings if f.counted_in_headline]
    assert len(counted) == 1
    assert counted[0].monthly_impact_usd == 150
    hot = [f for f in r.findings if not f.counted_in_headline]
    assert len(hot) == 1 and hot[0].evidence["department"] == "Legal"
    assert hot[0].evidence["inactive_share"] == pytest.approx(0.5)
    by_product = r.tables["by_product"].set_index("product")
    assert by_product.loc["X", "inactive_share"] == pytest.approx(0.25)


def test_missing_column_raises(thresholds):
    from ai_roi_toolkit.schemas import SchemaError

    with pytest.raises(SchemaError):
        seats.analyze(frame([{}]).drop(columns=["product"]), thresholds)

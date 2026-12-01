import pytest
from pydantic import ValidationError

from ai_roi_toolkit.config import BusinessCase
from ai_roi_toolkit.model import business_case as bcm


def simple(**kw):
    base = dict(
        name="t",
        monthly_volume=100,
        baseline_handle_minutes=60,
        loaded_labor_cost_hourly=60,
        automation_rate=1.0,
        accuracy=1.0,
        cost_per_error=0,
        human_review_rate=0,
        review_minutes=0,
        build_cost=1000,
        monthly_run_cost=0,
        annual_maintenance_pct=0,
        ramp_months=0,
        discount_rate_annual=0,
        horizon_months=12,
    )
    base.update(kw)
    return BusinessCase(**base)


def test_npv_hand_computed():
    bc = simple()
    cf = bcm.cash_flows(bc)
    assert cf.loc[0, "net"] == -1000
    assert (cf.loc[1:, "net"] == 6000).all()
    assert bcm.npv(bc) == pytest.approx(71000)
    assert bcm.payback_month(cf) == 1


def test_discounting():
    bc = simple(discount_rate_annual=0.12)
    r = (1.12) ** (1 / 12) - 1
    expected = -1000 + sum(6000 / (1 + r) ** m for m in range(1, 13))
    assert bcm.npv(bc) == pytest.approx(expected)


def test_ramp():
    cf = bcm.cash_flows(simple(ramp_months=4))
    assert list(cf["adoption"][:6]) == [0, 0.25, 0.5, 0.75, 1, 1]


def test_review_and_error_costs():
    bc = simple(
        accuracy=0.9,
        cost_per_error=50,
        human_review_rate=0.5,
        review_minutes=6,
        review_catch_rate=0.8,
    )
    row = bcm.cash_flows(bc).iloc[1]
    assert row["review_cost"] == pytest.approx(100 * 0.5 * 6 / 60 * 60)
    assert row["error_cost"] == pytest.approx(100 * 0.1 * (1 - 0.5 * 0.8) * 50)


def test_maintenance_and_run_cost():
    row = bcm.cash_flows(simple(annual_maintenance_pct=0.24, monthly_run_cost=500)).iloc[1]
    assert row["maintenance"] == pytest.approx(1000 * 0.24 / 12)
    assert row["run_cost"] == 500


def test_payback_never():
    cf = bcm.cash_flows(simple(build_cost=1e9))
    assert bcm.payback_month(cf) is None


def test_kill_criterion_is_break_even():
    bc = simple()
    kills = {k.param: k for k in bcm.kill_criteria(bc)}
    # NPV(a) = 72000 a - 1000 -> a = 1/72
    assert kills["automation_rate"].threshold == pytest.approx(1 / 72, rel=1e-4)
    assert kills["automation_rate"].direction == "below"
    for k in kills.values():
        if k.threshold is not None:
            assert bcm.npv(bcm._with(bc, **{k.param: k.threshold})) == pytest.approx(0, abs=1.0)


def test_kill_not_reachable():
    kills = {k.param: k for k in bcm.kill_criteria(simple())}
    assert kills["discount_rate_annual"].threshold is None


def test_negative_base_reports_break_even():
    bc = simple(build_cost=100000)
    assert bcm.npv(bc) < 0
    kills = {k.param: k for k in bcm.kill_criteria(bc)}
    k = kills["monthly_volume"]
    assert k.threshold > 100
    assert "Break-even" in k.note


def test_tornado_sorted_and_uses_ranges():
    bc = simple(sensitivity={"automation_rate": (0.5, 1.0)})
    t = bcm.tornado(bc)
    assert list(t["swing"]) == sorted(t["swing"], reverse=True)
    row = t.set_index("param").loc["automation_rate"]
    assert row["low_value"] == 0.5 and row["high_value"] == 1.0


def test_unknown_sensitivity_param_rejected():
    with pytest.raises(ValidationError):
        simple(sensitivity={"made_up": (1, 2)})


def test_analyze_default_example():
    from ai_roi_toolkit.config import load_business_case

    r = bcm.analyze(load_business_case())
    assert r.metrics["npv"] > 0
    assert r.metrics["payback_month"] is not None
    assert len(r.tables["kill_criteria"]) == len(bcm.KEY_PARAMS) - 1

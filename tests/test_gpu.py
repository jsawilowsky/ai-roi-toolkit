import numpy as np
import pandas as pd
import pytest

from ai_roi_toolkit.audit import gpu
from ai_roi_toolkit.config import GpuConfig, OffHours, Thresholds
from ai_roi_toolkit.findings import DAYS_PER_MONTH
from ai_roi_toolkit.schemas import GPU, validate_frame
from conftest import gpu_frame


def prepared(df, cfg=None):
    cfg = cfg or GpuConfig()
    v = validate_frame(df, GPU).df
    out, notes = gpu.add_sample_hours(v, cfg.max_sample_gap_minutes)
    return out, notes


def test_sample_hours_regular_interval():
    df, notes = prepared(gpu_frame(periods=8, freq="15min"))
    assert np.allclose(df["hours"], 0.25)
    assert notes == []


def test_long_gap_not_counted():
    a = gpu_frame(start="2026-10-05 00:00", periods=4, freq="15min")
    b = gpu_frame(start="2026-10-05 06:00", periods=4, freq="15min")
    df, notes = prepared(pd.concat([a, b]))
    assert df["hours"].sum() == pytest.approx(8 * 0.25)
    assert any("gap" in n for n in notes)


def test_single_sample_assumed_one_hour():
    df, notes = prepared(gpu_frame(periods=1))
    assert df["hours"].iloc[0] == 1.0
    assert notes


def test_idle_cost_formulas(thresholds):
    # Two hourly samples, util 0 and 50, $10/h: capacity cost 10*1 + 10*0.5 = 15; idle-hour cost 10.
    df = gpu_frame(periods=2, util=[0, 50])
    r = gpu.analyze(df, thresholds)
    g = r.tables["per_gpu"].iloc[0]
    assert g["idle_capacity_cost"] == pytest.approx(15.0)
    assert g["idle_hour_cost"] == pytest.approx(10.0)
    assert g["spend"] == pytest.approx(20.0)
    scale = DAYS_PER_MONTH / (2 / 24)
    assert r.metrics["ondemand_idle_monthly"] == pytest.approx(10 * scale)
    assert r.metrics["committed_idle_monthly"] == 0


def test_ondemand_vs_reserved_split(thresholds):
    df = pd.concat(
        [
            gpu_frame(gpu_id="od", pricing_model="on_demand", util=0, cost=4),
            gpu_frame(gpu_id="rs", pricing_model="reserved", util=0, cost=2),
        ]
    )
    r = gpu.analyze(df, thresholds)
    scale = r.metrics["monthly_scale_factor"]
    assert r.metrics["ondemand_idle_monthly"] == pytest.approx(4 * 24 * scale)
    assert r.metrics["committed_idle_monthly"] == pytest.approx(2 * 24 * scale)
    types = {f.impact_type for f in r.findings if f.monthly_impact_usd > 0}
    assert types == {"recoverable", "sunk"}


def test_all_idle_gpus(thresholds):
    df = pd.concat([gpu_frame(gpu_id=f"g{i}", periods=24 * 7, util=0.0) for i in range(3)])
    r = gpu.analyze(df, thresholds)
    g = r.tables["per_gpu"]
    assert (g["status"] == "red").all()
    assert g["always_idle"].all()
    assert not g["offhours_idle"].any()  # idle around the clock is not an off-hours pattern
    assert r.metrics["ondemand_idle_monthly"] == pytest.approx(r.metrics["spend_monthly"])
    rec = sum(f.monthly_impact_usd for f in r.findings if f.impact_type == "recoverable")
    assert rec == pytest.approx(r.metrics["ondemand_idle_monthly"])


def test_missing_timestamps_dropped(thresholds):
    df = gpu_frame(periods=5, util=50)
    df.loc[1, "timestamp"] = ""
    df.loc[2, "timestamp"] = "not a date"
    r = gpu.analyze(df, thresholds)
    assert r.metrics["gpus"] == 1
    assert any("timestamp" in n for n in r.notes)


def test_empty(thresholds):
    r = gpu.analyze(gpu_frame().iloc[0:0], thresholds)
    assert r.skipped
    assert r.metrics["gpus"] == 0


def test_busy_but_inefficient(thresholds):
    df = pd.concat(
        [
            gpu_frame(gpu_id="bad", util=90, sm=20, workload="inference"),
            gpu_frame(gpu_id="good", util=90, sm=70, workload="inference"),
        ]
    )
    r = gpu.analyze(df, thresholds)
    assert r.metrics["inefficient_gpus"] == ["bad"]
    assert any(f.id == "gpu-inefficient" for f in r.findings)


def test_no_sm_metric_skips_check(thresholds):
    r = gpu.analyze(gpu_frame(util=90), thresholds)
    assert r.metrics["inefficient_gpus"] == []
    assert any("sm_active_pct" in n for n in r.notes)


def test_off_hours_mask():
    ts = pd.Series(
        pd.to_datetime(
            ["2026-10-10 12:00", "2026-10-06 21:00", "2026-10-06 10:00", "2026-10-06 06:59"],
            utc=True,
        )
    )
    off, weekend, night = gpu.off_hours_mask(ts, GpuConfig())
    assert list(off) == [True, True, False, True]
    assert list(weekend) == [True, False, False, False]


def test_off_hours_respects_timezone():
    # 2026-10-06 14:00 UTC is 10:00 in New York (working hours) but 23:00 in Tokyo.
    ts = pd.Series(pd.to_datetime(["2026-10-06 14:00"], utc=True))
    ny = GpuConfig(off_hours=OffHours(timezone="America/New_York"))
    tk = GpuConfig(off_hours=OffHours(timezone="Asia/Tokyo"))
    assert not gpu.off_hours_mask(ts, ny)[0].iloc[0]
    assert gpu.off_hours_mask(ts, tk)[0].iloc[0]


def test_weekend_only_reserved_pattern(thresholds):
    ts = pd.date_range("2026-10-05", periods=14 * 24, freq="1h", tz="UTC")  # two full weeks
    util = np.where(ts.dayofweek >= 5, 0.0, 85.0)
    df = gpu_frame(start="2026-10-05", periods=len(ts), util=util, pricing_model="reserved")
    r = gpu.analyze(df, thresholds)
    g = r.tables["per_gpu"].iloc[0]
    assert g["offhours_pattern"] == "weekends"
    assert g["weekends_idle"] == g["weekends_observed"] == 2
    f = next(f for f in r.findings if f.id == "gpu-committed-offhours")
    assert "every weekend" in f.title
    assert f.impact_type == "sunk"


def test_inference_has_lower_bar():
    df = pd.concat(
        [
            gpu_frame(gpu_id="inf", util=35, workload="inference"),
            gpu_frame(gpu_id="trn", util=35, workload="training"),
        ]
    )
    r = gpu.analyze(df, Thresholds())
    status = r.tables["per_gpu"].set_index("gpu_id")["status"]
    assert status["inf"] == "amber"
    assert status["trn"] == "amber"
    df2 = pd.concat(
        [gpu_frame(gpu_id="inf", util=20, workload="inference"), gpu_frame(gpu_id="trn", util=20)]
    )
    status = gpu.analyze(df2, Thresholds()).tables["per_gpu"].set_index("gpu_id")["status"]
    assert status["inf"] == "amber" and status["trn"] == "red"


def test_unallocated_gpu(thresholds):
    r = gpu.analyze(gpu_frame(allocated=False, util=0, pricing_model="committed"), thresholds)
    assert r.tables["per_gpu"]["status"].iloc[0] == "unallocated"
    assert r.metrics["committed_idle_monthly"] > 0

import numpy as np
import pandas as pd
import pytest

from ai_roi_toolkit.config import Hitl
from ai_roi_toolkit.model import hitl


def cfg(**kw):
    base = dict(
        name="t",
        daily_volume=1000,
        confidence={"source": "beta", "a": 5, "b": 2, "samples": 5000, "seed": 1},
        calibration="identity",
        review_minutes_per_item=1.0,
        reviewer_loaded_cost_hourly=60,
        productive_hours_per_reviewer_day=6,
        review_catch_rate=1.0,
        cost_per_undetected_error=10,
    )
    base.update(kw)
    return Hitl(**base)


def test_calibration():
    c = np.array([0.0, 0.5, 1.0])
    assert list(hitl.accuracy_at(c, "identity")) == [0.0, 0.5, 1.0]
    pts = [(0.0, 0.2), (1.0, 1.0)]
    assert hitl.accuracy_at(np.array([0.5]), pts)[0] == pytest.approx(0.6)


def test_sweep_hand_computed(tmp_path):
    p = tmp_path / "conf.csv"
    pd.DataFrame({"confidence": [0.6, 0.9]}).to_csv(p, index=False)
    c = cfg(
        confidence={"source": "csv", "path": "conf.csv"},
        threshold_min=0.7,
        threshold_max=0.7,
        review_catch_rate=0.5,
    )
    conf = hitl.confidence_samples(c, base_dir=tmp_path)
    row = hitl.sweep(c, conf).iloc[0]
    # half the items (conf 0.6) are reviewed
    assert row["review_share"] == 0.5
    assert row["reviewed_per_day"] == 500
    assert row["review_cost_daily"] == pytest.approx(500 / 60 * 60)
    assert row["reviewer_fte"] == pytest.approx(500 / 60 / 6)
    assert row["reviewers_needed"] == 2
    # auto errors: 500 x 0.1; missed: 500 x 0.4 x 0.5
    assert row["undetected_errors_per_day"] == pytest.approx(50 + 100)
    assert row["error_cost_daily"] == pytest.approx(1500)


def test_recommended_is_minimum_and_u_shape():
    r = hitl.analyze(cfg())
    s = r.tables["sweep"]
    best = s["total_cost_daily"].min()
    assert r.metrics["total_cost_monthly"] == pytest.approx(best * 22)
    assert best <= s["total_cost_daily"].iloc[0] and best <= s["total_cost_daily"].iloc[-1]
    assert s["review_cost_daily"].is_monotonic_increasing


def test_zero_volume():
    r = hitl.analyze(cfg(daily_volume=0))
    assert r.metrics["reviewers_needed"] == 0
    assert r.metrics["total_cost_monthly"] == 0


def test_csv_bad_column(tmp_path):
    p = tmp_path / "c.csv"
    pd.DataFrame({"score": [0.5]}).to_csv(p, index=False)
    with pytest.raises(ValueError, match="confidence"):
        hitl.confidence_samples(cfg(confidence={"source": "csv", "path": str(p)}))


def test_csv_no_valid_values(tmp_path):
    p = tmp_path / "c.csv"
    pd.DataFrame({"confidence": [1.5, -1, "x"]}).to_csv(p, index=False)
    with pytest.raises(ValueError):
        hitl.confidence_samples(cfg(confidence={"source": "csv", "path": str(p)}))


def test_beta_is_seeded():
    a = hitl.confidence_samples(cfg())
    b = hitl.confidence_samples(cfg())
    assert np.array_equal(a, b)

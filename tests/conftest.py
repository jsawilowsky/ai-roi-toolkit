from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from ai_roi_toolkit.config import Pricing, Thresholds, WhatIf


@pytest.fixture
def thresholds() -> Thresholds:
    return Thresholds()


@pytest.fixture
def pricing() -> Pricing:
    return Pricing.model_validate(
        {
            "illustrative": True,
            "as_of": "2026-11-01",
            "models": {
                "big": {"input_per_1m": 10.0, "cached_input_per_1m": 1.0, "output_per_1m": 30.0},
                "mid": {"input_per_1m": 3.0, "cached_input_per_1m": 0.3, "output_per_1m": 15.0},
                "small": {"input_per_1m": 1.0, "cached_input_per_1m": 0.1, "output_per_1m": 5.0},
            },
        }
    )


@pytest.fixture
def whatif_off() -> WhatIf:
    """All levers disabled; tests switch on the one they check."""
    return WhatIf.model_validate(
        {
            "caching": {"enabled": False},
            "trimming": {"enabled": False},
            "routing": {"enabled": False, "cheap_model": "small"},
            "retries": {"enabled": False},
        }
    )


def gpu_frame(
    start: str = "2026-10-05 00:00",  # a Monday
    periods: int = 24,
    freq: str = "1h",
    gpu_id: str = "g0",
    util=0.0,  # noqa: ANN001
    sm=None,  # noqa: ANN001
    allocated: bool = True,
    workload: str = "training",
    pricing_model: str = "on_demand",
    cost: float = 10.0,
) -> pd.DataFrame:
    ts = pd.date_range(start, periods=periods, freq=freq, tz="UTC")
    util = np.broadcast_to(np.asarray(util, dtype=float), (periods,))
    sm_vals = (
        np.full(periods, np.nan)
        if sm is None
        else np.broadcast_to(np.asarray(sm, float), (periods,))
    )
    return pd.DataFrame(
        {
            "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "gpu_id": gpu_id,
            "node": "n0",
            "workload_type": workload,
            "allocated": allocated,
            "gpu_util_pct": util,
            "sm_active_pct": sm_vals,
            "dram_active_pct": np.nan,
            "hourly_cost": cost,
            "pricing_model": pricing_model,
        }
    )


def request_frame(rows: list[dict]) -> pd.DataFrame:
    base = {
        "timestamp": "2026-10-01T00:00:00Z",
        "use_case": "uc",
        "model": "mid",
        "input_tokens": 1000,
        "output_tokens": 100,
        "cached_tokens": 0,
        "latency_ms": 500,
        "retries": 0,
        "outcome": "resolved",
        "cost_usd": None,
    }
    out = []
    for i, r in enumerate(rows):
        d = dict(base, request_id=f"r{i}")
        d.update(r)
        out.append(d)
    return pd.DataFrame(out)


TODAY = dt.date(2026, 12, 1)

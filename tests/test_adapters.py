import datetime as dt

import pandas as pd
import pytest

from ai_roi_toolkit.adapters import (
    base,
    chatgpt_enterprise,
    dcgm,
    github_copilot,
    m365_copilot,
    nvidia_smi,
)
from ai_roi_toolkit.audit import gpu, seats
from ai_roi_toolkit.schemas import GPU, SEATS, validate_frame

AS_OF = dt.date(2026, 10, 31)


def test_last_activity_fallback():
    s = pd.Series(["2026-10-30", "2026-09-01", None])
    assert list(base.active_days_from_last_activity(s, AS_OF)) == [1, 0, 0]


def test_daily_counts_distinct_days_in_window():
    d = pd.DataFrame(
        {"u": ["a", "a", "a", "b"], "d": ["2026-10-30", "2026-10-30", "2026-10-15", "2026-10-01"]}
    )
    got = base.active_days_from_daily(d, "u", "d", AS_OF)
    assert got["a"] == 2 and "b" not in got


def test_apply_map_case_insensitive_and_helpful_error():
    df = pd.DataFrame({" User Principal Name ": ["x"], "LAST ACTIVITY DATE": ["2026-10-01"]})
    assert list(base.apply_map(df, m365_copilot.COLUMN_MAP).columns) == [
        "user_id",
        "last_active_date",
    ]
    with pytest.raises(KeyError, match="Update COLUMN_MAP"):
        base.apply_map(df.drop(columns=["LAST ACTIVITY DATE"]), m365_copilot.COLUMN_MAP)


def test_m365_with_directory_and_unassigned():
    export = pd.DataFrame(
        {"User Principal Name": ["a@x", "b@x"], "Last Activity Date": ["2026-10-29", ""]}
    )
    directory = pd.DataFrame({"user_id": ["a@x", "b@x"], "department": ["Legal", "Sales"]})
    out = m365_copilot.to_canonical(
        export, seat_cost_monthly=30, as_of=AS_OF, directory=directory, unassigned_seats=2
    )
    v = validate_frame(out, SEATS)
    assert len(v.df) == 4
    r = seats.analyze(v)
    assert r.metrics["inactive_seats"] == 3


def test_github_copilot():
    export = pd.DataFrame(
        {"assignee.login": ["dev1", "dev2"], "last_activity_at": ["2026-10-30T10:00:00Z", None]}
    )
    out = github_copilot.to_canonical(export, seat_cost_monthly=39, as_of=AS_OF)
    assert list(out["active_days_30d"]) == [1, 0]
    assert (out["department"] == "Unknown").all()


def test_chatgpt_daily_mode():
    export = pd.DataFrame(
        {
            "email": ["a", "a", "b"],
            "date": ["2026-10-02", "2026-10-03", "2026-08-01"],
            "messages": [3, 4, 1],
        }
    )
    out = chatgpt_enterprise.to_canonical(export, seat_cost_monthly=60, as_of=AS_OF, daily=True)
    out = out.set_index("user_id")
    assert out.loc["a", "active_days_30d"] == 2 and out.loc["a", "prompts_30d"] == 7
    assert out.loc["b", "active_days_30d"] == 0


def inventory():
    return pd.DataFrame(
        {
            "gpu_id": ["n1-0"],
            "node": ["n1"],
            "workload_type": ["inference"],
            "hourly_cost": [3.0],
            "pricing_model": ["reserved"],
        }
    )


def test_dcgm_pivot_and_scaling():
    long = pd.DataFrame(
        {
            "timestamp": ["2026-10-01T00:00:00Z"] * 3 + ["2026-10-01T01:00:00Z"] * 3,
            "metric": ["DCGM_FI_DEV_GPU_UTIL", "DCGM_FI_PROF_SM_ACTIVE", "DCGM_FI_PROF_DRAM_ACTIVE"]
            * 2,
            "Hostname": "n1",
            "gpu": 0,
            "value": [90, 0.25, 0.1, 85, 0.3, 0.1],
        }
    )
    out = dcgm.to_canonical(long, inventory())
    assert list(out.columns) == GPU.names
    assert out["sm_active_pct"].tolist() == [25.0, 30.0]
    r = gpu.analyze(out)
    assert r.metrics["inefficient_gpus"] == ["n1-0"]


def test_dcgm_unknown_gpu_raises():
    long = pd.DataFrame(
        {
            "timestamp": ["t"],
            "metric": ["DCGM_FI_DEV_GPU_UTIL"],
            "Hostname": "zz",
            "gpu": 0,
            "value": [1],
        }
    )
    with pytest.raises(ValueError, match="missing from inventory"):
        dcgm.to_canonical(long, inventory())


def test_nvidia_smi_log():
    log = pd.DataFrame(
        {
            "timestamp": ["2026/10/01 00:00:00.000", "2026/10/01 00:01:00.000"],
            " index": [0, 0],
            " utilization.gpu [%]": [" 40 %", " 0 %"],
            " utilization.memory [%]": [" 10 %", " 0 %"],
        }
    )
    out = nvidia_smi.to_canonical(log, inventory(), node="n1")
    v = validate_frame(out, GPU)
    assert len(v.df) == 2
    assert v.df["gpu_util_pct"].tolist() == [40.0, 0.0]
    assert v.df["sm_active_pct"].isna().all()

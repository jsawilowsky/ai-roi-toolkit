"""NVIDIA DCGM exporter (Prometheus) -> gpu_metrics.csv

Source: a Prometheus range query over the dcgm-exporter metrics, exported in long
format (one row per timestamp x GPU x metric), e.g. from the HTTP API
/api/v1/query_range flattened to CSV with columns:
    timestamp, metric, Hostname, gpu, value      (UUID may be used instead of gpu)

Metrics used:
    DCGM_FI_DEV_GPU_UTIL      percent (0-100): share of time a kernel was running.
                               Same meaning as nvidia-smi "utilization.gpu".
    DCGM_FI_PROF_SM_ACTIVE    ratio (0-1): share of cycles at least one warp was
                               active on an SM, averaged over all SMs. x100 here.
    DCGM_FI_PROF_DRAM_ACTIVE  ratio (0-1): share of cycles the memory interface was
                               busy. x100 here.
The PROF metrics need DCGM profiling enabled (not available on every GPU or in every
cloud). Without them, the "busy but inefficient" check is skipped.

DCGM does not know what a GPU costs or what it is for. Supply an `inventory` frame
with one row per GPU: gpu_id, node, workload_type, hourly_cost, pricing_model.
Allocation comes either from `allocation` (gpu_id, timestamp, allocated), e.g. from
kube-state-metrics or the scheduler, or defaults to True for every sample.
"""

from __future__ import annotations

import pandas as pd

from .base import finalize_gpu

METRICS = {
    "DCGM_FI_DEV_GPU_UTIL": ("gpu_util_pct", 1.0),
    "DCGM_FI_PROF_SM_ACTIVE": ("sm_active_pct", 100.0),
    "DCGM_FI_PROF_DRAM_ACTIVE": ("dram_active_pct", 100.0),
}


def to_canonical(
    long: pd.DataFrame,
    inventory: pd.DataFrame,
    *,
    allocation: pd.DataFrame | None = None,
    gpu_label: str = "gpu",
    host_label: str = "Hostname",
) -> pd.DataFrame:
    df = long[long["metric"].isin(METRICS)].copy()
    df["gpu_id"] = df[host_label].astype(str) + "-" + df[gpu_label].astype(str)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    for m, (_, factor) in METRICS.items():
        df.loc[df["metric"] == m, "value"] *= factor
    df["col"] = df["metric"].map({k: v[0] for k, v in METRICS.items()})
    wide = df.pivot_table(
        index=["timestamp", "gpu_id"], columns="col", values="value", aggfunc="mean"
    )
    wide = wide.reset_index()
    if "gpu_util_pct" not in wide:
        raise ValueError("export contains no DCGM_FI_DEV_GPU_UTIL samples")
    inv_cols = ["gpu_id", "node", "workload_type", "hourly_cost", "pricing_model"]
    missing = [c for c in inv_cols if c not in inventory]
    if missing:
        raise ValueError(f"inventory is missing column(s): {', '.join(missing)}")
    out = wide.merge(inventory[inv_cols], on="gpu_id", how="left")
    unknown = out["hourly_cost"].isna()
    if unknown.any():
        ids = sorted(out.loc[unknown, "gpu_id"].unique())[:5]
        raise ValueError(f"GPUs missing from inventory, e.g. {', '.join(ids)}")
    if allocation is not None:
        out = out.merge(
            allocation[["gpu_id", "timestamp", "allocated"]], on=["gpu_id", "timestamp"], how="left"
        )
        out["allocated"] = out["allocated"].fillna(False)
    else:
        out["allocated"] = True
    return finalize_gpu(out)

"""Cloud monitoring exports (AWS, Azure, GCP) -> gpu_metrics.csv

All three clouds can export metric time series as CSV in long format. This adapter
takes such an export with columns (timestamp, resource, metric, value), maps the
provider's metric names to canonical columns, and joins an inventory with cost and
purpose, exactly like the DCGM adapter.

Typical metric names (check what your agent actually publishes):

AWS CloudWatch with the CloudWatch agent's NVIDIA collector (namespace CWAgent):
    nvidia_smi_utilization_gpu     -> gpu_util_pct
    nvidia_smi_utilization_memory  -> dram_active_pct (approximation)
  Dimensions identify instance and GPU index; build `resource` from them.

Azure Monitor: for AKS, GPU metrics usually come from dcgm-exporter scraped by
  Azure Managed Prometheus; use the DCGM adapter on that export instead. For VMs,
  install the NVIDIA DCGM exporter or a custom metric agent; Azure does not publish
  GPU utilisation for VMs by default.

GCP Cloud Monitoring with the Ops Agent:
    agent.googleapis.com/gpu/utilization  -> gpu_util_pct
  GKE with DCGM metrics enabled publishes DCGM_FI_* series; use the DCGM adapter.

`hourly_cost` and `pricing_model` should come from your billing export (on-demand
vs reservation / savings plan / committed-use discount), not list prices.
"""

from __future__ import annotations

import pandas as pd

from .base import finalize_gpu

METRIC_MAPS: dict[str, dict[str, tuple[str, float]]] = {
    "aws": {
        "nvidia_smi_utilization_gpu": ("gpu_util_pct", 1.0),
        "nvidia_smi_utilization_memory": ("dram_active_pct", 1.0),
    },
    "gcp": {"agent.googleapis.com/gpu/utilization": ("gpu_util_pct", 1.0)},
    "azure": {},  # use the DCGM adapter (see module docstring)
}


def to_canonical(
    long: pd.DataFrame,
    inventory: pd.DataFrame,
    *,
    provider: str,
    metric_map: dict[str, tuple[str, float]] | None = None,
) -> pd.DataFrame:
    mm = metric_map or METRIC_MAPS[provider]
    if not mm:
        raise ValueError(f"no default metric map for {provider}; see the module docstring")
    df = long[long["metric"].isin(mm)].copy()
    df["value"] = pd.to_numeric(df["value"], errors="coerce") * df["metric"].map(
        {k: v[1] for k, v in mm.items()}
    )
    df["col"] = df["metric"].map({k: v[0] for k, v in mm.items()})
    wide = (
        df.pivot_table(
            index=["timestamp", "resource"], columns="col", values="value", aggfunc="mean"
        )
        .reset_index()
        .rename(columns={"resource": "gpu_id"})
    )
    wide["allocated"] = True
    inv = inventory[["gpu_id", "node", "workload_type", "hourly_cost", "pricing_model"]]
    return finalize_gpu(wide.merge(inv, on="gpu_id", how="left"))

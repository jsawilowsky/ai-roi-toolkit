"""nvidia-smi CSV logs -> gpu_metrics.csv

Source: a log produced on each node by, for example,
    nvidia-smi --query-gpu=timestamp,index,uuid,utilization.gpu,utilization.memory \
               --format=csv,nounits -l 60 >> gpu.log
with the node name added (or one file per node, passed with `node=`).

utilization.gpu is the share of time any kernel was running (same as
DCGM_FI_DEV_GPU_UTIL). utilization.memory is the share of time device memory was
being read or written; it is used as dram_active_pct, an approximation. nvidia-smi
cannot report SM activity, so sm_active_pct is left blank and the "busy but
inefficient" check is skipped; use DCGM for that.
"""

from __future__ import annotations

import pandas as pd

from .base import finalize_gpu


def _clean_header(c: str) -> str:
    return str(c).strip().split(" [")[0]


def to_canonical(
    log: pd.DataFrame, inventory: pd.DataFrame, *, node: str | None = None
) -> pd.DataFrame:
    df = log.rename(columns=_clean_header)
    for c in ("utilization.gpu", "utilization.memory"):
        if c in df:
            df[c] = pd.to_numeric(
                df[c].astype(str).str.replace("%", "").str.strip(), errors="coerce"
            )
    if node is not None:
        df["node"] = node
    df["gpu_id"] = df["node"].astype(str) + "-" + df["index"].astype(str).str.strip()
    out = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(df["timestamp"], errors="coerce", format="mixed"),
            "gpu_id": df["gpu_id"],
            "gpu_util_pct": df["utilization.gpu"],
            "dram_active_pct": df.get("utilization.memory"),
            "allocated": True,
        }
    )
    inv = inventory[["gpu_id", "node", "workload_type", "hourly_cost", "pricing_model"]]
    return finalize_gpu(out.merge(inv, on="gpu_id", how="left"))

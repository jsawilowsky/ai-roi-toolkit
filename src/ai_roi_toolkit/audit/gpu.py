"""Audit module 2: GPU utilisation.

Question: how much of the GPU capacity we pay for does useful work, and where is it
sitting idle?
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import GpuConfig, Thresholds
from ..findings import DAYS_PER_MONTH, Calc, Finding, ModuleResult, fmt_pct, fmt_usd
from ..schemas import GPU, Validated, validate_frame

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def add_sample_hours(df: pd.DataFrame, max_gap_minutes: float) -> tuple[pd.DataFrame, list[str]]:
    """Weight each sample by the time until the next sample of the same GPU.

    The last sample of each GPU, and any sample followed by a gap longer than
    `max_gap_minutes`, is weighted by that GPU's median interval instead, so a
    collector outage is not counted as hours of usage or idleness.
    """
    notes: list[str] = []
    df = df.sort_values(["gpu_id", "timestamp"]).drop_duplicates(["gpu_id", "timestamp"])
    nxt = df.groupby("gpu_id")["timestamp"].shift(-1)
    gap_h = (nxt - df["timestamp"]).dt.total_seconds() / 3600.0
    med = gap_h.groupby(df["gpu_id"]).transform("median")
    global_med = float(gap_h.median()) if gap_h.notna().any() else np.nan
    if np.isnan(global_med):
        global_med = 1.0
        if len(df):
            notes.append(
                "gpu_metrics: only one sample per GPU; each sample is assumed to cover 1 hour"
            )
    med = med.fillna(global_med)
    max_gap_h = max_gap_minutes / 60.0
    too_long = gap_h > max_gap_h
    if too_long.any():
        notes.append(
            f"gpu_metrics: {int(too_long.sum())} gap(s) longer than {max_gap_minutes:g} min "
            "between samples were not counted as hours"
        )
    df = df.copy()
    df["hours"] = gap_h.where(gap_h.notna() & ~too_long, med).clip(upper=max_gap_h)
    return df, notes


def off_hours_mask(ts: pd.Series, cfg: GpuConfig) -> tuple[pd.Series, pd.Series, pd.Series]:
    oh = cfg.off_hours
    local = ts.dt.tz_convert(oh.timezone)
    hour, dow = local.dt.hour, local.dt.dayofweek
    weekend = (dow >= 5) if oh.weekends else pd.Series(False, index=ts.index)
    if oh.weekday_start_hour > oh.weekday_end_hour:
        night = (hour >= oh.weekday_start_hour) | (hour < oh.weekday_end_hour)
    else:
        night = (hour >= oh.weekday_start_hour) & (hour < oh.weekday_end_hour)
    night = night & ~weekend
    return weekend | night, weekend, night


def _wavg(values: pd.Series, weights: pd.Series) -> float:
    m = values.notna() & weights.notna()
    w = weights[m].sum()
    return float((values[m] * weights[m]).sum() / w) if w > 0 else float("nan")


def _mode(s: pd.Series) -> str:
    m = s.dropna().mode()
    return str(m.iloc[0]) if len(m) else "unknown"


def per_gpu(df: pd.DataFrame, cfg: GpuConfig) -> pd.DataFrame:
    """One row per GPU with utilisation, idle hours and cost metrics."""
    rows = []
    for gpu_id, g in df.groupby("gpu_id", sort=True):
        alloc = g["allocated"].fillna(False).astype(bool)
        idle = g["gpu_util_pct"] < cfg.idle_util_pct
        off, weekend, night = g["off"], g["weekend"], g["night"]
        cost_h = g["hourly_cost"] * g["hours"]
        sm_rows = alloc & g["sm_active_pct"].notna()
        busy_ineff = (
            (g["gpu_util_pct"] > cfg.busy_util_pct) & (g["sm_active_pct"] < cfg.inefficient_sm_pct)
        ) & sm_rows
        sm_hours = g.loc[sm_rows, "hours"].sum()
        # Weekend-by-weekend: share of each weekend's hours that were idle.
        wk = g[weekend]
        if len(wk):
            local = wk["timestamp"].dt.tz_convert(cfg.off_hours.timezone)
            iso = local.dt.isocalendar()
            key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
            per_weekend = (wk["hours"] * (wk["gpu_util_pct"] < cfg.idle_util_pct)).groupby(
                key
            ).sum() / wk["hours"].groupby(key).sum()
            weekends_total = int(len(per_weekend))
            weekends_idle = int((per_weekend >= 0.9).sum())
        else:
            weekends_total = weekends_idle = 0
        rows.append(
            {
                "gpu_id": gpu_id,
                "node": _mode(g["node"]),
                "workload_type": _mode(g["workload_type"]),
                "pricing_model": _mode(g["pricing_model"]),
                "hourly_cost": _wavg(g["hourly_cost"], g["hours"]),
                "hours": g["hours"].sum(),
                "allocated_hours": g.loc[alloc, "hours"].sum(),
                "mean_util_allocated": _wavg(g.loc[alloc, "gpu_util_pct"], g.loc[alloc, "hours"]),
                "mean_util_all": _wavg(g["gpu_util_pct"], g["hours"]),
                "mean_sm_allocated": _wavg(g.loc[alloc, "sm_active_pct"], g.loc[alloc, "hours"]),
                "mean_dram_allocated": _wavg(
                    g.loc[alloc, "dram_active_pct"], g.loc[alloc, "hours"]
                ),
                "idle_allocated_hours": g.loc[alloc & idle, "hours"].sum(),
                "idle_hours": g.loc[idle, "hours"].sum(),
                "spend": cost_h.sum(),
                "idle_capacity_cost": (cost_h * (1 - g["gpu_util_pct"] / 100.0)).sum(),
                "idle_hour_cost": cost_h[idle].sum(),
                "offhours_idle_cost": cost_h[idle & off].sum(),
                "offhours_hours": g.loc[off, "hours"].sum(),
                "offhours_idle_share": (
                    g.loc[off & idle, "hours"].sum() / g.loc[off, "hours"].sum()
                    if g.loc[off, "hours"].sum() > 0
                    else float("nan")
                ),
                "weekend_idle_share": (
                    g.loc[weekend & idle, "hours"].sum() / g.loc[weekend, "hours"].sum()
                    if g.loc[weekend, "hours"].sum() > 0
                    else float("nan")
                ),
                "night_idle_share": (
                    g.loc[night & idle, "hours"].sum() / g.loc[night, "hours"].sum()
                    if g.loc[night, "hours"].sum() > 0
                    else float("nan")
                ),
                "weekday_daytime_idle_share": (
                    g.loc[~off & idle, "hours"].sum() / g.loc[~off, "hours"].sum()
                    if g.loc[~off, "hours"].sum() > 0
                    else float("nan")
                ),
                "weekends_observed": weekends_total,
                "weekends_idle": weekends_idle,
                "inefficient_share": (
                    g.loc[busy_ineff, "hours"].sum() / sm_hours if sm_hours > 0 else float("nan")
                ),
            }
        )
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["status"] = [_status(r, cfg) for r in out.itertuples()]
    out["inefficient"] = out["inefficient_share"].fillna(0) >= cfg.inefficient_share_flag
    flag = cfg.off_hours.idle_share_flag
    always_idle = out["weekday_daytime_idle_share"].fillna(0) >= flag
    weekend_idle = out["weekend_idle_share"].fillna(0) >= flag
    night_idle = out["night_idle_share"].fillna(0) >= flag
    overall = out["offhours_idle_share"].fillna(0) >= flag
    out["always_idle"] = always_idle
    # Off-hours pattern: idle off-hours but working in the weekday daytime.
    out["offhours_idle"] = ~always_idle & (weekend_idle | night_idle | overall)
    out["offhours_pattern"] = np.select(
        [weekend_idle & night_idle, weekend_idle, night_idle],
        ["nights and weekends", "weekends", "nights"],
        default="off-hours",
    )
    out.loc[~out["offhours_idle"], "offhours_pattern"] = ""
    return out


def _status(r, cfg: GpuConfig) -> str:  # noqa: ANN001
    if r.allocated_hours == 0 or np.isnan(r.mean_util_allocated):
        return "unallocated"
    th = cfg.workloads.get(r.workload_type) or cfg.workloads.get("unassigned")
    if th is None:
        return "ok"
    if r.mean_util_allocated < th.red_below_pct:
        return "red"
    if r.mean_util_allocated < th.amber_below_pct:
        return "amber"
    return "ok"


def heatmap(df: pd.DataFrame, cfg: GpuConfig) -> pd.DataFrame:
    """Fleet share of GPU-hours that were idle, by local weekday x hour (7 x 24)."""
    local = df["timestamp"].dt.tz_convert(cfg.off_hours.timezone)
    idle_h = df["hours"] * (df["gpu_util_pct"] < cfg.idle_util_pct)
    frame = pd.DataFrame(
        {"dow": local.dt.dayofweek, "hour": local.dt.hour, "idle": idle_h, "h": df["hours"]}
    )
    g = frame.groupby(["dow", "hour"])[["idle", "h"]].sum()
    share = (g["idle"] / g["h"]).unstack("hour")
    return share.reindex(index=range(7), columns=range(24))


def analyze(data: pd.DataFrame | Validated, thresholds: Thresholds | None = None) -> ModuleResult:
    th = thresholds or Thresholds()
    cfg = th.gpu
    v = data if isinstance(data, Validated) else validate_frame(data, GPU)
    res = ModuleResult(
        module="gpu",
        title="GPU utilisation",
        question="How much of the GPU capacity we pay for does useful work?",
        notes=list(v.notes),
    )
    df = v.df
    if df.empty:
        res.skipped = "No usable GPU samples were provided."
        res.metrics = {"gpus": 0, "ondemand_idle_monthly": 0.0, "committed_idle_monthly": 0.0}
        return res

    df, gap_notes = add_sample_hours(df, cfg.max_sample_gap_minutes)
    res.notes += gap_notes
    df["off"], df["weekend"], df["night"] = off_hours_mask(df["timestamp"], cfg)
    sm_available = bool(df["sm_active_pct"].notna().any())
    if not sm_available:
        res.notes.append(
            "gpu_metrics: no sm_active_pct values, so the 'busy but inefficient' check was "
            "skipped. Enable DCGM profiling metrics (DCGM_FI_PROF_SM_ACTIVE) to run it."
        )

    window_h = (df["timestamp"].max() - df["timestamp"].min()).total_seconds() / 3600 + df.groupby(
        "gpu_id"
    )["hours"].median().median()
    window_days = max(window_h / 24.0, 1 / 24)
    scale = DAYS_PER_MONTH / window_days

    g = per_gpu(df, cfg)
    if not sm_available:
        g["inefficient"] = False
    committed_mask = g["pricing_model"].isin(["reserved", "committed"])
    ondemand_mask = g["pricing_model"] == "on_demand"

    m = {
        "gpus": int(len(g)),
        "window_days": window_days,
        "monthly_scale_factor": scale,
        "gpu_hours": float(g["hours"].sum()),
        "spend_monthly": float(g["spend"].sum() * scale),
        "mean_util_allocated": _wavg(g["mean_util_allocated"], g["allocated_hours"]),
        "idle_capacity_cost_monthly": float(g["idle_capacity_cost"].sum() * scale),
        "idle_capacity_ondemand_monthly": float(
            g.loc[ondemand_mask, "idle_capacity_cost"].sum() * scale
        ),
        "idle_capacity_committed_monthly": float(
            g.loc[committed_mask, "idle_capacity_cost"].sum() * scale
        ),
        "ondemand_idle_monthly": float(g.loc[ondemand_mask, "idle_hour_cost"].sum() * scale),
        "committed_idle_monthly": float(g.loc[committed_mask, "idle_hour_cost"].sum() * scale),
        "idle_allocated_gpu_hours": float(g["idle_allocated_hours"].sum()),
        "status_counts": {k: int(v) for k, v in g["status"].value_counts().items()},
        "inefficient_gpus": g.loc[g["inefficient"], "gpu_id"].tolist(),
        "offhours_idle_gpus": g.loc[g["offhours_idle"], "gpu_id"].tolist(),
        "sm_available": sm_available,
    }
    res.metrics = m
    res.tables = {"per_gpu": g}
    res.charts = {"heatmap": heatmap(df, cfg), "per_gpu": g}

    oh = cfg.off_hours
    res.calcs += [
        Calc(
            id="gpu-hours",
            title="GPU-hours and monthly scaling",
            formula=(
                "Each sample is weighted by the time to the GPU's next sample (gaps longer than "
                "max_sample_gap_minutes fall back to the GPU's median interval). Monthly figures = "
                "observed figure x (30.44 / days observed)."
            ),
            result=f"{m['gpu_hours']:,.0f} GPU-hours over {window_days:.1f} days; x{scale:.3f}",
            config_keys=["gpu.max_sample_gap_minutes"],
        ),
        Calc(
            id="gpu-idle-hour-cost",
            title="Idle GPU-hour cost (used in the headline)",
            formula=(
                "sum(hourly_cost x hours) over samples with gpu_util_pct < "
                f"{cfg.idle_util_pct:g}%, split by pricing_model, scaled to a month"
            ),
            result=(
                f"on-demand {fmt_usd(m['ondemand_idle_monthly'])}/mo (recoverable); "
                f"reserved/committed {fmt_usd(m['committed_idle_monthly'])}/mo (already paid)"
            ),
            config_keys=["gpu.idle_util_pct"],
            caveat=(
                "Only hours where the GPU was essentially doing nothing are counted, because "
                "those are the hours you can switch off. This is the conservative figure."
            ),
        ),
        Calc(
            id="gpu-idle-capacity-cost",
            title="Unused-capacity cost (upper bound)",
            formula="sum(hourly_cost x hours x (1 - gpu_util_pct / 100)), scaled to a month",
            result=(
                f"{fmt_usd(m['idle_capacity_cost_monthly'])}/mo "
                f"(on-demand {fmt_usd(m['idle_capacity_ondemand_monthly'])}, "
                f"reserved/committed {fmt_usd(m['idle_capacity_committed_monthly'])})"
            ),
            caveat=(
                "gpu_util_pct is the share of time any kernel was running, not the share of the "
                "GPU's compute in use, so this figure is a rough ceiling, not a saving you can "
                "bank. A GPU at 70% util still needs to be on."
            ),
        ),
        Calc(
            id="gpu-underutilised",
            title="Underutilisation bands",
            formula=(
                "Time-weighted average gpu_util_pct while allocated, compared with per-workload "
                "bands: "
                + "; ".join(
                    f"{k} red < {w.red_below_pct:g}%, amber < {w.amber_below_pct:g}%"
                    for k, w in cfg.workloads.items()
                )
            ),
            result=", ".join(f"{k}: {v}" for k, v in m["status_counts"].items()),
            config_keys=["gpu.workloads"],
            caveat=(
                "Inference has a lower bar because serving capacity must absorb traffic peaks "
                "without breaching latency targets; some idle headroom is the price of a "
                "responsive service."
            ),
        ),
        Calc(
            id="gpu-inefficient",
            title="Busy but inefficient",
            formula=(
                f"Share of allocated hours with gpu_util_pct > {cfg.busy_util_pct:g} and "
                f"sm_active_pct < {cfg.inefficient_sm_pct:g}; flagged when >= "
                f"{fmt_pct(cfg.inefficient_share_flag)}"
            ),
            result=", ".join(m["inefficient_gpus"]) or "none flagged",
            config_keys=["gpu.busy_util_pct", "gpu.inefficient_sm_pct"],
            caveat=(
                "nvidia-smi 'utilization' reports the share of time at least one kernel is "
                "running. A single small kernel keeps it near 100% while most streaming "
                "multiprocessors sit idle. DCGM's SM-active metric measures how much of the chip "
                "is actually working."
            ),
        ),
        Calc(
            id="gpu-offhours",
            title="Off-hours idle",
            formula=(
                f"Off-hours = weekdays {oh.weekday_start_hour:02d}:00-{oh.weekday_end_hour:02d}:00"
                + (" plus weekends" if oh.weekends else "")
                + f" ({oh.timezone}). A GPU is flagged when >= {fmt_pct(oh.idle_share_flag)} of "
                "its off-hours were idle."
            ),
            result=", ".join(m["offhours_idle_gpus"]) or "none flagged",
            config_keys=["gpu.off_hours"],
        ),
    ]

    _findings(res, g, scale, th)
    return res


def _gpu_list(ids: list[str], n: int = 6) -> str:
    return ", ".join(ids[:n]) + (f" and {len(ids) - n} more" if len(ids) > n else "")


def _findings(res: ModuleResult, g: pd.DataFrame, scale: float, th: Thresholds) -> None:
    eff = th.effort
    ondemand = g[g["pricing_model"] == "on_demand"]
    committed = g[g["pricing_model"].isin(["reserved", "committed"])]

    # On-demand: off-hours shutdown, then whatever idle time remains.
    oh_flag = ondemand[ondemand["offhours_idle"]]
    oh_cost = float(oh_flag["offhours_idle_cost"].sum() * scale)
    if oh_cost > 0:
        nodes = sorted(oh_flag["node"].unique())
        res.findings.append(
            Finding(
                id="gpu-offhours-ondemand",
                module="gpu",
                kind="gpu_offhours_shutdown",
                severity="red",
                title=f"Shut down {len(oh_flag)} on-demand GPUs nights and weekends",
                detail=(
                    f"{_gpu_list(oh_flag['gpu_id'].tolist())} (node {', '.join(nodes)}) sat idle "
                    f"for {fmt_pct(oh_flag['offhours_idle_share'].mean())} of off-hours "
                    f"({' / '.join(sorted(oh_flag['offhours_pattern'].unique()))}) while still "
                    "billed by the hour."
                ),
                action=(
                    "Add scheduled shutdown or scale-to-zero autoscaling outside working hours."
                ),
                monthly_impact_usd=oh_cost,
                impact_type="recoverable",
                effort=eff.get("gpu_offhours_shutdown", "low"),
                calc_ref="gpu-idle-hour-cost",
                evidence={"gpus": oh_flag["gpu_id"].tolist(), "nodes": nodes},
            )
        )
    rest = float(ondemand["idle_hour_cost"].sum() * scale) - oh_cost
    if rest > 1:
        res.findings.append(
            Finding(
                id="gpu-ondemand-idle",
                module="gpu",
                kind="gpu_ondemand_idle",
                severity="amber",
                title="Release idle on-demand GPU-hours",
                detail=(
                    "On-demand GPUs were idle (util < "
                    f"{th.gpu.idle_util_pct:g}%) for hours not covered by the off-hours schedule."
                ),
                action="Release on-demand instances when jobs finish; set idle-timeout policies.",
                monthly_impact_usd=rest,
                impact_type="recoverable",
                effort=eff.get("gpu_ondemand_idle", "low"),
                calc_ref="gpu-idle-hour-cost",
            )
        )

    # Reserved / committed: already paid, so the action is to move work onto them.
    c_flag = committed[committed["offhours_idle"]]
    c_cost = float(c_flag["idle_hour_cost"].sum() * scale)
    if c_cost > 0:
        kinds = " / ".join(sorted(c_flag["pricing_model"].unique()))
        patterns = c_flag["offhours_pattern"].unique()
        if len(patterns) == 1 and patterns[0] == "weekends":
            when = "idle every weekend"
            evidence_txt = (
                f"idle on {int(c_flag['weekends_idle'].min())} of "
                f"{int(c_flag['weekends_observed'].max())} weekends observed, busy on weekdays"
            )
        else:
            when = "idle off-hours"
            evidence_txt = f"idle for {fmt_pct(c_flag['offhours_idle_share'].mean())} of off-hours"
        res.findings.append(
            Finding(
                id="gpu-committed-offhours",
                module="gpu",
                kind="gpu_reserved_consolidation",
                severity="amber",
                title=f"{len(c_flag)} {kinds} GPUs {when}",
                detail=(
                    f"{_gpu_list(c_flag['gpu_id'].tolist())} were {evidence_txt}. This capacity "
                    "is already paid for, so switching it off saves nothing."
                ),
                action=(
                    "Schedule batch jobs, evaluations or dev work onto these GPUs at weekends "
                    "instead of buying on-demand capacity; right-size the next reservation."
                ),
                monthly_impact_usd=c_cost,
                impact_type="sunk",
                effort=eff.get("gpu_reserved_consolidation", "high"),
                calc_ref="gpu-idle-hour-cost",
                evidence={"gpus": c_flag["gpu_id"].tolist(), "pattern": list(patterns)},
            )
        )
    c_rest = float(committed["idle_hour_cost"].sum() * scale) - c_cost
    if c_rest > 1:
        never = committed[committed["always_idle"]]["gpu_id"].tolist()
        extra = (
            f" {len(never)} GPU(s) were idle around the clock: {_gpu_list(never)}." if never else ""
        )
        res.findings.append(
            Finding(
                id="gpu-committed-idle",
                module="gpu",
                kind="gpu_reserved_consolidation",
                severity="amber",
                title="Put idle reserved/committed GPUs to work",
                detail="Reserved or committed GPU-hours went unused." + extra,
                action=(
                    "Move on-demand or queued work onto this capacity before buying more; "
                    "reduce the commitment at renewal if it stays idle."
                ),
                monthly_impact_usd=c_rest,
                impact_type="sunk",
                effort=eff.get("gpu_reserved_consolidation", "high"),
                calc_ref="gpu-idle-hour-cost",
                evidence={"always_idle_gpus": never},
            )
        )

    ineff = g[g["inefficient"]]
    if len(ineff):
        res.findings.append(
            Finding(
                id="gpu-inefficient",
                module="gpu",
                kind="gpu_inefficient",
                severity="amber",
                title=f"{len(ineff)} {_plural_workload(ineff)} GPUs look busy but are inefficient",
                detail=(
                    f"{_gpu_list(ineff['gpu_id'].tolist())} report "
                    f"{ineff['mean_util_allocated'].mean():.0f}% utilisation but only "
                    f"{ineff['mean_sm_allocated'].mean():.0f}% SM activity: the GPU is "
                    "'on' but most of its compute is unused."
                ),
                action=(
                    "Profile the serving stack: increase batch size or concurrency, use a "
                    "smaller GPU or MIG partition, or co-locate another model."
                ),
                monthly_impact_usd=0.0,
                impact_type="none",
                effort=eff.get("gpu_inefficient", "medium"),
                calc_ref="gpu-inefficient",
                evidence={
                    "gpus": ineff["gpu_id"].tolist(),
                    "monthly_spend_on_these": float(ineff["spend"].sum() * scale),
                },
            )
        )

    red = g[g["status"] == "red"]
    if len(red):
        res.findings.append(
            Finding(
                id="gpu-underutilised",
                module="gpu",
                kind="gpu_underutilized",
                severity="amber",
                title=f"{len(red)} GPUs in the red underutilisation band",
                detail=(
                    f"{_gpu_list(red['gpu_id'].tolist())} averaged below their workload's red "
                    "threshold while allocated."
                ),
                action="Right-size these allocations or pack more work onto fewer GPUs.",
                monthly_impact_usd=0.0,
                impact_type="none",
                effort=eff.get("gpu_underutilized", "medium"),
                calc_ref="gpu-underutilised",
                evidence={
                    "gpus": red["gpu_id"].tolist(),
                    "unused_capacity_cost_monthly": float(red["idle_capacity_cost"].sum() * scale),
                },
            )
        )


def _plural_workload(df: pd.DataFrame) -> str:
    w = df["workload_type"].unique()
    return str(w[0]) if len(w) == 1 else "mixed-workload"

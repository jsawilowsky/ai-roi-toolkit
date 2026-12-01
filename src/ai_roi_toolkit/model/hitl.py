"""Model module 5: human-in-the-loop staffing.

Question: where should the auto-approve confidence threshold sit, and how many
reviewers does that need?
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import ConfidenceBeta, ConfidenceCsv, Hitl
from ..findings import Calc, ModuleResult, fmt_pct, fmt_usd


def confidence_samples(cfg: Hitl, base_dir: Path | None = None) -> np.ndarray:
    c = cfg.confidence
    if isinstance(c, ConfidenceBeta):
        rng = np.random.default_rng(c.seed)
        return rng.beta(c.a, c.b, size=c.samples)
    assert isinstance(c, ConfidenceCsv)
    path = Path(c.path)
    if not path.is_absolute() and base_dir is not None:
        path = base_dir / path
    df = pd.read_csv(path)
    if c.column not in df.columns:
        raise ValueError(f"{path}: no column '{c.column}'")
    vals = pd.to_numeric(df[c.column], errors="coerce").dropna().to_numpy(dtype=float)
    vals = vals[(vals >= 0) & (vals <= 1)]
    if len(vals) == 0:
        raise ValueError(f"{path}: no confidence values between 0 and 1")
    return vals


def accuracy_at(conf: np.ndarray, calibration) -> np.ndarray:  # noqa: ANN001
    """Probability the model is right at each confidence score."""
    if calibration == "identity":
        return np.clip(conf, 0, 1)
    xs, ys = zip(*calibration, strict=True)
    return np.interp(conf, xs, ys)


def sweep(cfg: Hitl, conf: np.ndarray) -> pd.DataFrame:
    acc = accuracy_at(conf, cfg.calibration)
    err = 1 - acc
    thresholds = np.round(
        np.arange(
            cfg.threshold_min, cfg.threshold_max + cfg.threshold_step / 2, cfg.threshold_step
        ),
        6,
    )
    rows = []
    v = cfg.daily_volume
    for t in thresholds:
        review = conf < t
        share = float(review.mean())
        reviewed = v * share
        review_hours = reviewed * cfg.review_minutes_per_item / 60
        fte = review_hours / cfg.productive_hours_per_reviewer_day
        review_cost = review_hours * cfg.reviewer_loaded_cost_hourly
        auto_errors = v * float((err * ~review).mean())
        missed = v * float((err * review).mean()) * (1 - cfg.review_catch_rate)
        error_cost = (auto_errors + missed) * cfg.cost_per_undetected_error
        rows.append(
            {
                "threshold": float(t),
                "review_share": share,
                "reviewed_per_day": reviewed,
                "reviewer_fte": fte,
                "reviewers_needed": math.ceil(fte - 1e-9) if fte > 0 else 0,
                "undetected_errors_per_day": auto_errors + missed,
                "review_cost_daily": review_cost,
                "error_cost_daily": error_cost,
                "total_cost_daily": review_cost + error_cost,
            }
        )
    df = pd.DataFrame(rows)
    for c in ("review_cost", "error_cost", "total_cost"):
        df[f"{c}_monthly"] = df[f"{c}_daily"] * cfg.operating_days_per_month
    return df


def analyze(cfg: Hitl, base_dir: Path | None = None) -> ModuleResult:
    conf = confidence_samples(cfg, base_dir)
    df = sweep(cfg, conf)
    best = df.loc[df["total_cost_daily"].idxmin()]
    no_review = df.iloc[0]  # lowest threshold = least review
    all_review = df.iloc[-1]
    res = ModuleResult(
        module="hitl",
        title=f"Human-in-the-loop staffing: {cfg.name}",
        question=(
            "Where should the auto-approve threshold sit, and how many reviewers does it need?"
        ),
    )
    res.metrics = {
        "name": cfg.name,
        "recommended_threshold": float(best["threshold"]),
        "review_share": float(best["review_share"]),
        "reviewers_needed": int(best["reviewers_needed"]),
        "reviewer_fte": float(best["reviewer_fte"]),
        "total_cost_monthly": float(best["total_cost_monthly"]),
        "review_cost_monthly": float(best["review_cost_monthly"]),
        "error_cost_monthly": float(best["error_cost_monthly"]),
        "undetected_errors_per_day": float(best["undetected_errors_per_day"]),
        "cost_at_lowest_threshold_monthly": float(no_review["total_cost_monthly"]),
        "cost_at_highest_threshold_monthly": float(all_review["total_cost_monthly"]),
        "confidence_source": cfg.confidence.source,
        "samples": int(len(conf)),
        "mean_confidence": float(conf.mean()),
    }
    res.tables = {"sweep": df}
    res.charts = {"sweep": df, "recommended": float(best["threshold"])}
    res.calcs += [
        Calc(
            id="hitl-sweep",
            title="Threshold sweep",
            formula=(
                "For threshold t: items with confidence < t go to review. reviewer FTE = volume x "
                "share reviewed x minutes / 60 / productive hours per reviewer; review cost uses "
                "fractional FTE x hourly cost. Undetected errors = sum over auto-approved items of "
                "(1 - accuracy(c)) + reviewed errors x (1 - catch rate). Accuracy(c) is "
                "interpolated from the calibration points."
            ),
            result=(
                f"minimum total cost at t = {best['threshold']:.2f}: "
                f"{fmt_usd(best['total_cost_monthly'])}/mo, "
                f"{int(best['reviewers_needed'])} reviewers "
                f"({best['reviewer_fte']:.1f} FTE), {fmt_pct(best['review_share'])} reviewed"
            ),
            inputs={
                "daily volume": cfg.daily_volume,
                "confidence": f"{cfg.confidence.source} ({len(conf):,} samples)",
                "review minutes": cfg.review_minutes_per_item,
                "reviewer cost/h": cfg.reviewer_loaded_cost_hourly,
                "cost per undetected error": cfg.cost_per_undetected_error,
                "catch rate": cfg.review_catch_rate,
            },
            config_keys=["hitl.yaml"],
            caveat=(
                "Depends on the model being calibrated: if a 0.9-confidence answer is right far "
                "less than 90% of the time, measure the real accuracy per confidence band on a "
                "labelled sample and enter it as calibration points. Costs use fractional FTE; "
                "staffing in whole people costs more at low volumes."
            ),
        )
    ]
    return res

"""Model module 4: business case calculator.

Question: is a proposed AI use case worth funding, and which assumption would kill it?
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import BusinessCase
from ..findings import Calc, ModuleResult, fmt_pct, fmt_usd

# Assumptions shown in the tornado chart and kill criteria, with a plain label.
KEY_PARAMS: dict[str, str] = {
    "automation_rate": "Automation rate",
    "accuracy": "Accuracy",
    "monthly_volume": "Monthly volume",
    "baseline_handle_minutes": "Baseline handle time (min)",
    "loaded_labor_cost_hourly": "Loaded labour cost ($/h)",
    "cost_per_error": "Cost per error",
    "human_review_rate": "Human review rate",
    "review_minutes": "Minutes per review",
    "build_cost": "Build cost",
    "monthly_run_cost": "Monthly run cost",
    "annual_maintenance_pct": "Annual maintenance %",
    "ramp_months": "Adoption ramp (months)",
    "discount_rate_annual": "Discount rate",
}
FRACTIONS = {
    "automation_rate",
    "accuracy",
    "human_review_rate",
    "review_catch_rate",
    "annual_maintenance_pct",
}


def monthly_rate(annual: float) -> float:
    return (1 + annual) ** (1 / 12) - 1


def cash_flows(bc: BusinessCase) -> pd.DataFrame:
    """Month 0 holds the build cost; months 1..horizon hold operating cash flows."""
    m = np.arange(0, bc.horizon_months + 1)
    ramp = (
        np.ones_like(m, dtype=float) if bc.ramp_months <= 0 else np.minimum(1.0, m / bc.ramp_months)
    )
    ramp[0] = 0.0
    automated = bc.monthly_volume * ramp * bc.automation_rate
    labor_saved = automated * bc.baseline_handle_minutes / 60 * bc.loaded_labor_cost_hourly
    review_cost = (
        automated * bc.human_review_rate * bc.review_minutes / 60 * bc.loaded_labor_cost_hourly
    )
    escaped = automated * (1 - bc.accuracy) * (1 - bc.human_review_rate * bc.review_catch_rate)
    error_cost = escaped * bc.cost_per_error
    run = np.where(m > 0, bc.monthly_run_cost, 0.0)
    maint = np.where(m > 0, bc.build_cost * bc.annual_maintenance_pct / 12, 0.0)
    build = np.where(m == 0, bc.build_cost, 0.0)
    net = labor_saved - review_cost - error_cost - run - maint - build
    disc = (1 + monthly_rate(bc.discount_rate_annual)) ** m
    df = pd.DataFrame(
        {
            "month": m,
            "adoption": ramp,
            "automated_items": automated,
            "labor_saved": labor_saved,
            "review_cost": review_cost,
            "error_cost": error_cost,
            "run_cost": run,
            "maintenance": maint,
            "build_cost": build,
            "net": net,
            "discounted": net / disc,
        }
    )
    df["cumulative"] = df["net"].cumsum()
    df["cumulative_discounted"] = df["discounted"].cumsum()
    return df


def npv(bc: BusinessCase) -> float:
    return float(cash_flows(bc)["discounted"].sum())


def payback_month(cf: pd.DataFrame) -> int | None:
    """First month in which cumulative (undiscounted) cash flow is >= 0, after month 0."""
    hit = cf[(cf["month"] > 0) & (cf["cumulative"] >= 0)]
    return int(hit["month"].iloc[0]) if len(hit) else None


def _with(bc: BusinessCase, **kw: float) -> BusinessCase:
    data = bc.model_dump()
    for k, val in kw.items():
        data[k] = int(round(val)) if k in ("ramp_months", "horizon_months") else val
    return BusinessCase.model_validate(data)


def _bounds(bc: BusinessCase, param: str) -> tuple[float, float]:
    if param in bc.sensitivity:
        return bc.sensitivity[param]
    base = getattr(bc, param)
    lo, hi = base * (1 - bc.sensitivity_default_pct), base * (1 + bc.sensitivity_default_pct)
    if param in FRACTIONS:
        lo, hi = max(lo, 0.0), min(hi, 1.0)
    if param == "discount_rate_annual":
        hi = min(hi, 0.99)
    return lo, hi


def tornado(bc: BusinessCase) -> pd.DataFrame:
    base = npv(bc)
    rows = []
    for p, label in KEY_PARAMS.items():
        lo, hi = _bounds(bc, p)
        n_lo, n_hi = npv(_with(bc, **{p: lo})), npv(_with(bc, **{p: hi}))
        rows.append(
            {
                "param": p,
                "label": label,
                "base_value": getattr(bc, p),
                "low_value": lo,
                "high_value": hi,
                "npv_low": n_lo,
                "npv_high": n_hi,
                "swing": abs(n_hi - n_lo),
                "base_npv": base,
            }
        )
    return pd.DataFrame(rows).sort_values("swing", ascending=False).reset_index(drop=True)


@dataclass
class KillCriterion:
    param: str
    label: str
    base_value: float
    threshold: float | None
    direction: str  # "below" or "above": the project goes NPV-negative on this side
    note: str


def kill_criteria(bc: BusinessCase, tol: float = 1e-6) -> list[KillCriterion]:
    """For each key assumption, holding all others fixed, find the value where NPV = 0."""
    base_npv = npv(bc)
    out: list[KillCriterion] = []
    for p, label in KEY_PARAMS.items():
        if p == "ramp_months":
            continue  # integer months; shown in the tornado instead
        base = float(getattr(bc, p))
        if p in FRACTIONS:
            lo_b, hi_b = 0.0, 1.0
        elif p == "discount_rate_annual":
            lo_b, hi_b = 0.0, 0.99
        else:
            lo_b, hi_b = 0.0, max(base * 5, 1.0)

        def f(x: float, p: str = p) -> float:
            return npv(_with(bc, **{p: x}))

        found = None
        for a, b in ((lo_b, base), (base, hi_b)):
            fa, fb = f(a), f(b)
            if np.sign(fa) != np.sign(fb) and fa != fb:
                for _ in range(80):
                    mid = (a + b) / 2
                    fm = f(mid)
                    if np.sign(fm) == np.sign(fa):
                        a, fa = mid, fm
                    else:
                        b = mid
                    if b - a < tol * max(1.0, abs(base)):
                        break
                found = (a + b) / 2
                break
        if found is None:
            note = (
                "Not a kill risk within a plausible range (0 to 5x the base value)."
                if base_npv > 0
                else "No value in a plausible range makes the project NPV-positive."
            )
            out.append(KillCriterion(p, label, base, None, "", note))
            continue
        # Which side is bad? Probe slightly beyond the threshold, away from base.
        direction = "below" if found < base else "above"
        if base_npv <= 0:
            direction = "below" if found > base else "above"
            op = ">=" if direction == "below" else "<="
            note = f"Break-even requires {label.lower()} {op} this value."
        else:
            margin = (found - base) / base if base else float("inf")
            note = f"{abs(margin) * 100:.0f}% {'below' if found < base else 'above'} the base case."
        out.append(KillCriterion(p, label, base, float(found), direction, note))
    return out


def analyze(bc: BusinessCase) -> ModuleResult:
    cf = cash_flows(bc)
    value = float(cf["discounted"].sum())
    pb = payback_month(cf)
    tor = tornado(bc)
    kills = kill_criteria(bc)
    kill_df = pd.DataFrame([k.__dict__ for k in kills])
    full = cf[cf["month"] == cf["month"].max()].iloc[0]
    res = ModuleResult(
        module="business_case",
        title=f"Business case: {bc.name}",
        question="Is this proposed use case worth funding, and what would kill it?",
    )
    res.metrics = {
        "name": bc.name,
        "npv": value,
        "payback_month": pb,
        "horizon_months": bc.horizon_months,
        "total_net_undiscounted": float(cf["net"].sum()),
        "steady_state_monthly_net": float(full["net"]),
        "steady_state_monthly_benefit": float(full["labor_saved"]),
        "most_sensitive": tor.iloc[0]["label"] if len(tor) else None,
        "inputs": bc.model_dump(exclude={"sensitivity"}),
    }
    res.tables = {"cash_flows": cf, "tornado": tor, "kill_criteria": kill_df}
    res.charts = {"cash_flows": cf, "tornado": tor}
    res.calcs += [
        Calc(
            id="bc-monthly",
            title="Monthly cash flow",
            formula=(
                "adoption_m = min(1, m / ramp_months); automated = volume x adoption x "
                "automation_rate; labour saved = automated x handle_min / 60 x labour_rate; "
                "review = automated x review_rate x review_min / 60 x labour_rate; "
                "errors = automated x (1 - accuracy) x (1 - review_rate x catch_rate) x "
                "cost_per_error; net = labour saved - review - errors - run cost - "
                "build x maintenance% / 12; month 0 = -build cost"
            ),
            result=f"steady-state net {fmt_usd(float(full['net']))}/mo",
            inputs={k: v for k, v in bc.model_dump().items() if k != "sensitivity"},
            config_keys=["business_case.yaml"],
            caveat=(
                "Labour savings are only real if the freed hours are redeployed or headcount "
                "changes. Count them as cash only with a plan for those hours."
            ),
        ),
        Calc(
            id="bc-npv",
            title="NPV and payback",
            formula=(
                "NPV = sum(net_m / (1 + r_m)^m), r_m = (1 + annual rate)^(1/12) - 1; payback = "
                "first month cumulative undiscounted cash flow >= 0"
            ),
            result=(
                f"NPV {fmt_usd(value)} over {bc.horizon_months} months; payback "
                + (f"month {pb}" if pb else "not within horizon")
            ),
            inputs={"discount_rate_annual": fmt_pct(bc.discount_rate_annual, 1)},
        ),
        Calc(
            id="bc-tornado",
            title="Sensitivity (tornado)",
            formula=(
                "NPV recomputed with each assumption at its low and high value, all others at "
                f"base. Ranges from the YAML, else +/-{fmt_pct(bc.sensitivity_default_pct)}."
            ),
            result=f"largest swing: {res.metrics['most_sensitive']}",
        ),
        Calc(
            id="bc-kill",
            title="Kill criteria",
            formula=(
                "For each assumption, all others held at base, bisection search for the value "
                "where NPV = 0, within 0 to 5x base (0-1 for rates)."
            ),
            result="; ".join(
                f"{k.label} {k.direction} {_fmt_param(k.param, k.threshold)}"
                for k in kills
                if k.threshold is not None
            )
            or "none within range",
            caveat="One-at-a-time thresholds; two assumptions going wrong together hurt sooner.",
        ),
    ]
    return res


def _fmt_param(param: str, x: float | None) -> str:
    if x is None:
        return "n/a"
    if param in FRACTIONS or param == "discount_rate_annual":
        return fmt_pct(x, 1)
    if param in ("build_cost", "monthly_run_cost", "cost_per_error", "loaded_labor_cost_hourly"):
        return fmt_usd(x)
    if param in ("monthly_volume",):
        return f"{x:,.0f}"
    return f"{x:,.1f}"


format_param = _fmt_param

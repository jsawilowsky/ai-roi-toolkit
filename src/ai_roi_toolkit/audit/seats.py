"""Audit module 1: AI seat utilisation.

Question: how many of the AI licences we pay for are actually used, and what do the
unused ones cost each month?
"""

from __future__ import annotations

import pandas as pd

from ..config import SeatConfig, Thresholds
from ..findings import Calc, Finding, ModuleResult, fmt_pct, fmt_usd, slug
from ..schemas import SEATS, Validated, validate_frame

TIERS = ["inactive", "light", "regular", "power"]


def classify(active_days: pd.Series, cfg: SeatConfig) -> pd.Series:
    """Map active_days_30d to a usage tier using the configured lower bounds."""
    t = cfg.tiers
    days = active_days.astype(float)
    out = pd.Series("power", index=active_days.index, dtype="object")
    out[days < t.power_min] = "regular"
    out[days < t.regular_min] = "light"
    out[days < t.light_min] = "inactive"
    return pd.Categorical(out, categories=TIERS, ordered=True)


def _summarise(df: pd.DataFrame, by: list[str], reclaim: list[str]) -> pd.DataFrame:
    if df.empty:
        cols = by + ["paid_seats", "active_seats", "inactive", "light", "regular", "power"]
        return pd.DataFrame(
            columns=cols
            + ["inactive_share", "monthly_cost", "idle_cost_monthly", "seats_to_reclaim"]
        )
    tier_counts = (
        df.groupby(by + ["tier"], observed=False).size().unstack("tier", fill_value=0)
    ).reindex(columns=TIERS, fill_value=0)
    g = df.groupby(by)
    out = pd.DataFrame(
        {
            "paid_seats": g.size(),
            "monthly_cost": g["seat_cost_monthly"].sum(),
            "idle_cost_monthly": g.apply(
                lambda x: x.loc[x["tier"].isin(reclaim), "seat_cost_monthly"].sum(),
                include_groups=False,
            ),
            "seats_to_reclaim": g.apply(
                lambda x: int(x["tier"].isin(reclaim).sum()), include_groups=False
            ),
        }
    ).join(tier_counts)
    out["active_seats"] = out["paid_seats"] - out["inactive"]
    out["inactive_share"] = out["inactive"] / out["paid_seats"]
    cols = ["paid_seats", "active_seats", *TIERS, "inactive_share", "monthly_cost"]
    cols += ["idle_cost_monthly", "seats_to_reclaim"]
    return out[cols].reset_index()


def analyze(data: pd.DataFrame | Validated, thresholds: Thresholds | None = None) -> ModuleResult:
    th = thresholds or Thresholds()
    cfg = th.seats
    v = data if isinstance(data, Validated) else validate_frame(data, SEATS)
    df = v.df.copy()
    res = ModuleResult(
        module="seats",
        title="AI seat utilisation",
        question="How many of the AI licences we pay for are used, and what do idle ones cost?",
        notes=list(v.notes),
    )
    if df.empty:
        res.skipped = "No seat records were provided, so there is nothing to measure."
        res.metrics = {"paid_seats": 0, "active_seats": 0, "idle_cost_monthly": 0.0}
        return res

    df["department"] = df["department"].fillna("Unassigned")
    df["user_id"] = df["user_id"].fillna("")
    unassigned = df["user_id"] == ""
    # An unassigned seat has nobody to be active, whatever the export says.
    df.loc[unassigned, "active_days_30d"] = 0
    df["tier"] = classify(df["active_days_30d"], cfg)
    reclaim = list(cfg.reclaim_tiers)

    by_product = _summarise(df, ["product"], reclaim)
    by_dept = _summarise(df, ["product", "department"], reclaim)
    funnel = by_product[["product", "paid_seats", "active_seats"]].copy()
    funnel["regular_plus"] = by_product["regular"] + by_product["power"]
    funnel["power"] = by_product["power"]

    paid = len(df)
    active = int((df["tier"] != "inactive").sum())
    idle_cost = float(df.loc[df["tier"].isin(reclaim), "seat_cost_monthly"].sum())
    total_cost = float(df["seat_cost_monthly"].sum())
    to_reclaim = int(df["tier"].isin(reclaim).sum())

    res.metrics = {
        "paid_seats": paid,
        "active_seats": active,
        "inactive_seats": int((df["tier"] == "inactive").sum()),
        "unassigned_seats": int(unassigned.sum()),
        "seats_to_reclaim": to_reclaim,
        "reclaim_tiers": reclaim,
        "monthly_seat_spend": total_cost,
        "idle_cost_monthly": idle_cost,
        "idle_cost_annual": idle_cost * 12,
        "active_share": active / paid if paid else 0.0,
        "tier_counts": {t: int((df["tier"] == t).sum()) for t in TIERS},
    }
    res.tables = {"by_product": by_product, "by_product_department": by_dept, "funnel": funnel}
    res.charts = {"funnel": funnel}

    t = cfg.tiers
    res.calcs.append(
        Calc(
            id="seats-tiers",
            title="Usage tiers",
            formula=(
                f"inactive: active_days_30d = 0; light: {t.light_min}-{t.regular_min - 1}; "
                f"regular: {t.regular_min}-{t.power_min - 1}; power: {t.power_min}+. "
                "Seats with a blank user_id (purchased, unassigned) are inactive."
            ),
            result=", ".join(f"{k}: {v:,}" for k, v in res.metrics["tier_counts"].items()),
            config_keys=["seats.tiers"],
        )
    )
    res.calcs.append(
        Calc(
            id="seats-idle-cost",
            title="Monthly idle-seat cost",
            formula="sum(seat_cost_monthly) over seats whose tier is in reclaim_tiers",
            result=fmt_usd(idle_cost),
            inputs={"reclaim_tiers": reclaim, "seats counted": to_reclaim, "paid seats": paid},
            config_keys=["seats.reclaim_tiers"],
            caveat=(
                "Assumes a reclaimed seat stops being billed at the next renewal or true-down. "
                "Annual contracts may only allow reductions at the anniversary date."
            ),
        )
    )

    effort = th.effort.get("seat_reclaim", "low")
    for _, row in by_product.sort_values("idle_cost_monthly", ascending=False).iterrows():
        if row["seats_to_reclaim"] == 0:
            continue
        depts = by_dept[(by_dept["product"] == row["product"])]
        n_unassigned = int(depts.loc[depts["department"] == "Unassigned", "inactive"].sum())
        depts = depts[depts["department"] != "Unassigned"]
        worst = depts.sort_values("inactive_share", ascending=False).head(3)
        worst_txt = ", ".join(
            f"{r.department} {fmt_pct(r.inactive_share)}"
            for r in worst.itertuples()
            if r.inactive > 0
        )
        res.findings.append(
            Finding(
                id=f"seats-reclaim-{slug(row['product'])}",
                module="seats",
                kind="seat_reclaim",
                severity="red" if row["inactive_share"] >= 0.25 else "amber",
                title=(f"Reclaim {int(row['seats_to_reclaim']):,} unused {row['product']} seats"),
                detail=(
                    f"{int(row['inactive']):,} of {int(row['paid_seats']):,} seats "
                    f"({fmt_pct(row['inactive_share'])}) had no activity in 30 days. "
                    f"Highest inactive share: {worst_txt}."
                    + (
                        f" Includes {n_unassigned} purchased seats never assigned to anyone."
                        if n_unassigned
                        else ""
                    )
                ),
                action=(
                    "Remove or reassign these seats before the next renewal; "
                    "introduce a 30-day inactivity reclaim policy."
                ),
                monthly_impact_usd=float(row["idle_cost_monthly"]),
                impact_type="recoverable",
                effort=effort,
                calc_ref="seats-idle-cost",
                evidence={
                    "product": row["product"],
                    "paid_seats": int(row["paid_seats"]),
                    "seats_to_reclaim": int(row["seats_to_reclaim"]),
                    "inactive_share": float(row["inactive_share"]),
                },
            )
        )

    hot = by_dept[
        (by_dept["paid_seats"] >= cfg.hotspot_min_seats)
        & (by_dept["inactive_share"] >= cfg.hotspot_inactive_share)
        & (by_dept["department"] != "Unassigned")
    ].sort_values("inactive_share", ascending=False)
    for r in hot.itertuples():
        res.findings.append(
            Finding(
                id=f"seats-hotspot-{slug(r.product)}-{slug(r.department)}",
                module="seats",
                kind="seat_reclaim",
                severity="red",
                title=f"{fmt_pct(r.inactive_share)} of {r.product} seats in {r.department} unused",
                detail=(
                    f"{int(r.inactive)} of {int(r.paid_seats)} seats inactive for 30 days, "
                    f"costing {fmt_usd(r.idle_cost_monthly)} a month. Low adoption in one team "
                    "usually means the tool does not fit its work, or nobody showed them how."
                ),
                action=(
                    f"Ask {r.department} leadership whether the tool fits their work; "
                    "reclaim seats or run targeted enablement."
                ),
                monthly_impact_usd=float(r.idle_cost_monthly),
                impact_type="recoverable",
                effort=effort,
                calc_ref="seats-idle-cost",
                counted_in_headline=False,  # already inside the product-level finding
                evidence={
                    "product": r.product,
                    "department": r.department,
                    "inactive_share": float(r.inactive_share),
                },
            )
        )
    return res

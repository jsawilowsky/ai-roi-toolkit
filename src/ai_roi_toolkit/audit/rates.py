"""Audit module 3b: effective rate check.

Question: for the same model, are we paying far more than the provider's list price
because the usage reaches us through a reseller, a wrapper product or a marketplace?
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from ..config import Pricing, Thresholds
from ..findings import Calc, Finding, ModuleResult, fmt_usd, slug
from ..schemas import INVOICES, Validated, validate_frame


def list_cost(df: pd.DataFrame, pricing: Pricing) -> pd.Series:
    """List-price cost of the reported tokens, with no caching discount (NaN if unknown)."""
    pin = df["underlying_model"].map({k: v.input_per_1m for k, v in pricing.models.items()})
    pout = df["underlying_model"].map({k: v.output_per_1m for k, v in pricing.models.items()})
    return (
        df["input_tokens"].astype(float) * pin.astype(float)
        + df["output_tokens"].astype(float) * pout.astype(float)
    ) / 1e6


def analyze(
    data: pd.DataFrame | Validated,
    pricing: Pricing,
    thresholds: Thresholds | None = None,
    today: dt.date | None = None,
) -> ModuleResult:
    th = thresholds or Thresholds()
    cfg = th.rates
    v = data if isinstance(data, Validated) else validate_frame(data, INVOICES)
    res = ModuleResult(
        module="rates",
        title="Effective rate check",
        question="Are we paying far above list price for the same models through intermediaries?",
        notes=list(v.notes),
    )
    age = pricing.age_days(today)
    if age > cfg.pricing_stale_days:
        res.notes.append(
            f"pricing.yaml is {age} days old (as_of {pricing.as_of}); markups are measured "
            "against stale list prices. Update it before relying on these figures."
        )
    df = v.df.copy()
    if df.empty:
        res.skipped = "No invoice lines were provided."
        res.metrics = {"excess_monthly": 0.0, "unverifiable_monthly": 0.0}
        return res

    df["list_cost"] = list_cost(df, pricing)
    reason = pd.Series("", index=df.index, dtype="object")
    reason[df["underlying_model"].notna() & ~df["underlying_model"].isin(list(pricing.models))] = (
        "model not in pricing.yaml"
    )
    reason[df["input_tokens"].isna() | df["output_tokens"].isna()] = "no token usage reported"
    reason[df["underlying_model"].isna()] = "underlying model not disclosed"
    reason[(reason == "") & ~(df["list_cost"] > 0)] = "zero reported usage"
    df["unverifiable_reason"] = reason
    df["verifiable"] = reason == ""
    months = max(df["period"].nunique(), 1)

    ver = df[df["verifiable"]]
    g = ver.groupby(["vendor", "channel", "underlying_model"], observed=True)
    by_vendor = pd.DataFrame(
        {
            "amount": g["amount_usd"].sum(),
            "list_cost": g["list_cost"].sum(),
            "input_tokens": g["input_tokens"].sum(),
            "output_tokens": g["output_tokens"].sum(),
            "departments": g["department"].agg(lambda s: ", ".join(sorted(s.dropna().unique()))),
        }
    ).reset_index()
    if len(by_vendor):
        by_vendor["markup"] = by_vendor["amount"] / by_vendor["list_cost"]
        tokens = by_vendor["input_tokens"] + by_vendor["output_tokens"]
        by_vendor["effective_per_1m"] = by_vendor["amount"] / tokens * 1e6
        by_vendor["list_per_1m"] = by_vendor["list_cost"] / tokens * 1e6
        by_vendor["excess"] = np.maximum(
            by_vendor["amount"] - cfg.acceptable_markup * by_vendor["list_cost"], 0
        )
        by_vendor["excess_monthly"] = by_vendor["excess"] / months
        by_vendor["amount_monthly"] = by_vendor["amount"] / months
        by_vendor = by_vendor.sort_values("markup", ascending=False)

    unver = df[~df["verifiable"]]
    unver_tbl = (
        unver.groupby(["vendor", "channel", "unverifiable_reason"], observed=True)["amount_usd"]
        .sum()
        .div(months)
        .rename("amount_monthly")
        .reset_index()
    )
    by_channel = (
        df.groupby("channel", observed=True)["amount_usd"].sum().div(months).rename("monthly")
    ).reset_index()

    excess_m = float(by_vendor["excess_monthly"].sum()) if len(by_vendor) else 0.0
    res.metrics = {
        "months_observed": months,
        "spend_monthly": float(df["amount_usd"].sum() / months),
        "verifiable_spend_monthly": float(ver["amount_usd"].sum() / months),
        "unverifiable_monthly": float(unver["amount_usd"].sum() / months),
        "excess_monthly": excess_m,
        "acceptable_markup": cfg.acceptable_markup,
        "pricing_as_of": str(pricing.as_of),
        "pricing_age_days": age,
        "pricing_stale": age > cfg.pricing_stale_days,
    }
    res.tables = {"by_vendor": by_vendor, "unverifiable": unver_tbl, "by_channel": by_channel}
    res.charts = {"by_vendor": by_vendor}
    res.calcs += [
        Calc(
            id="rates-markup",
            title="Markup over list price",
            formula=(
                "markup = invoiced amount / list cost, where list cost = (input_tokens x "
                "input_price + output_tokens x output_price) / 1,000,000 for the disclosed "
                "underlying model. No caching discount is assumed, so the list cost is the "
                "highest the provider would charge and the markup is conservative."
            ),
            result=(
                "; ".join(f"{r.vendor}: {r.markup:.1f}x" for r in by_vendor.itertuples())
                if len(by_vendor)
                else "no verifiable invoice lines"
            ),
            inputs={"pricing as_of": str(pricing.as_of), "months observed": months},
            config_keys=["pricing.yaml"],
        ),
        Calc(
            id="rates-excess",
            title="Spend above an acceptable markup",
            formula=(
                f"excess = max(amount - {cfg.acceptable_markup:g} x list cost, 0), summed per "
                "vendor and divided by the number of billing months"
            ),
            result=f"{fmt_usd(excess_m)}/mo",
            config_keys=["rates.acceptable_markup"],
            caveat=(
                "Intermediaries often bundle real value: user interface, single sign-on, data "
                "residency, support, indemnities. A markup is a reason to ask what you are paying "
                "for, not proof of waste. Only the spend above the acceptable markup is counted."
            ),
        ),
    ]

    for r in by_vendor.itertuples() if len(by_vendor) else []:
        if r.excess_monthly <= 0:
            continue
        res.findings.append(
            Finding(
                id=f"rates-markup-{slug(r.vendor)}",
                module="rates",
                kind="rate_markup",
                severity="red" if r.markup >= cfg.review_markup else "amber",
                title=f"{r.vendor} charges {r.markup:.1f}x list price for {r.underlying_model}",
                detail=(
                    f"Effective {fmt_usd(r.effective_per_1m, 2)} per 1M tokens vs list "
                    f"{fmt_usd(r.list_per_1m, 2)} ({r.channel}; used by "
                    f"{r.departments or 'unknown'}). Spend: {fmt_usd(r.amount_monthly)}/mo."
                ),
                action=(
                    "Ask the vendor what the premium buys; renegotiate, or move the workload to "
                    "a direct or marketplace contract if the bundled features are not needed."
                ),
                monthly_impact_usd=float(r.excess_monthly),
                impact_type="opportunity",
                effort=th.effort.get("rate_markup", "medium"),
                calc_ref="rates-excess",
                evidence={
                    "vendor": r.vendor,
                    "channel": r.channel,
                    "model": r.underlying_model,
                    "markup": float(r.markup),
                    "effective_per_1m": float(r.effective_per_1m),
                    "list_per_1m": float(r.list_per_1m),
                },
            )
        )
    for r in unver_tbl.itertuples():
        res.findings.append(
            Finding(
                id=f"rates-unverifiable-{slug(r.vendor)}",
                module="rates",
                kind="rate_unverifiable",
                severity="amber",
                title=f"Cannot verify what {r.vendor} charges per unit of AI usage",
                detail=(f"{fmt_usd(r.amount_monthly)}/mo ({r.channel}): {r.unverifiable_reason}."),
                action=(
                    "Require usage reporting (model and token counts) as a condition of renewal."
                ),
                monthly_impact_usd=0.0,
                impact_type="none",
                effort=th.effort.get("rate_unverifiable", "low"),
                calc_ref="rates-markup",
                evidence={"vendor": r.vendor, "monthly_spend": float(r.amount_monthly)},
            )
        )
    return res

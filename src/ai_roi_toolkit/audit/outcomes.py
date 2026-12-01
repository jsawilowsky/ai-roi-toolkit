"""Audit module 3: cost per outcome.

Question: what does each successful result cost, by use case and model, and which
changes would lower it?
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import Pricing, Thresholds, WhatIf
from ..findings import DAYS_PER_MONTH, Calc, Finding, ModuleResult, fmt_pct, fmt_usd, slug
from ..schemas import LLM_REQUESTS, Validated, validate_frame


def token_cost(
    df: pd.DataFrame,
    pricing: Pricing,
    *,
    replay_retries: bool = True,
    model_col: str = "model",
) -> pd.Series:
    """Cost in USD of each request from token counts and per-1M prices.

    cost per attempt = (input - cached) x input_price + cached x cached_price
                       + output x output_price            (prices per 1M tokens)
    total            = cost per attempt x (1 + retries)    if retries replay the request
    Models missing from pricing get NaN.
    """
    p = pd.DataFrame({k: v.model_dump() for k, v in pricing.models.items()}).T
    model = df[model_col]
    inp = df["input_tokens"].astype(float)
    cached = df["cached_tokens"].astype(float).fillna(0).clip(upper=inp)
    out = df["output_tokens"].astype(float)
    pin = model.map(p["input_per_1m"]).astype(float)
    pca = model.map(p["cached_input_per_1m"]).astype(float)
    pout = model.map(p["output_per_1m"]).astype(float)
    per_attempt = ((inp - cached) * pin + cached * pca + out * pout) / 1e6
    retries = df["retries"].astype(float).fillna(0)
    return per_attempt * (1 + retries) if replay_retries else per_attempt


def _cost_per_success(df: pd.DataFrame, by: list[str], success: list[str]) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(
            columns=by + ["requests", "successes", "success_rate", "total_cost", "cost_per_success"]
        )
    d = df.assign(_ok=df["outcome"].isin(success))
    g = d.groupby(by)
    out = pd.DataFrame(
        {
            "requests": g.size(),
            "successes": g["_ok"].sum(),
            "total_cost": g["cost"].sum(),
            "avg_retries": g["retries"].mean(),
            "retry_cost": g["retry_cost"].sum(),
            "mean_latency_ms": g["latency_ms"].mean(),
        }
    )
    out["success_rate"] = out["successes"] / out["requests"]
    out["cost_per_request"] = out["total_cost"] / out["requests"]
    out["cost_per_success"] = np.where(
        out["successes"] > 0, out["total_cost"] / out["successes"].clip(lower=1), np.nan
    )
    return out.reset_index()


def what_if(
    df: pd.DataFrame, pricing: Pricing, wi: WhatIf, replay: bool
) -> tuple[pd.DataFrame, dict]:
    """Apply levers in order (caching, trimming, routing, retries).

    Returns a table of incremental savings per lever (observed window, not monthly)
    and details used in the report. Each lever is measured against the scenario left
    by the previous one, so the savings add up without double counting.
    """
    s = df[
        ["model", "use_case", "input_tokens", "output_tokens", "cached_tokens", "retries"]
    ].copy()
    s["input_tokens"] = s["input_tokens"].astype(float)
    s["output_tokens"] = s["output_tokens"].astype(float)
    s["cached_tokens"] = s["cached_tokens"].astype(float).fillna(0)
    s["retries"] = s["retries"].astype(float).fillna(0)
    priced = s["model"].isin(list(pricing.models))
    s = s[priced]
    base = token_cost(s, pricing, replay_retries=replay).sum()
    rows = []
    detail: dict = {"baseline_cost": float(base), "unpriced_requests": int((~priced).sum())}
    current = base

    def step(name: str, enabled: bool, assumption: str, mutate) -> None:  # noqa: ANN001
        nonlocal current
        if enabled:
            mutate()
            new = token_cost(s, pricing, replay_retries=replay).sum()
        else:
            new = current
        rows.append(
            {
                "lever": name,
                "enabled": enabled,
                "assumption": assumption,
                "saving": float(current - new),
                "cost_after": float(new),
            }
        )
        current = new

    c = wi.caching

    def _cache() -> None:
        s["cached_tokens"] = np.maximum(
            s["cached_tokens"], c.target_cached_share * s["input_tokens"]
        )

    step(
        "Prompt caching",
        c.enabled,
        f"{fmt_pct(c.target_cached_share)} of input tokens cached",
        _cache,
    )

    t = wi.trimming

    def _trim() -> None:
        f = 1 - t.input_reduction_pct / 100
        s["input_tokens"] = s["input_tokens"] * f
        s["cached_tokens"] = np.minimum(s["cached_tokens"], s["input_tokens"])

    step("Prompt trimming", t.enabled, f"input tokens reduced {t.input_reduction_pct:g}%", _trim)

    r = wi.routing
    route_mask = (
        s["use_case"].isin(r.use_cases)
        & (s["input_tokens"] < r.max_input_tokens)
        & (s["model"] != r.cheap_model)
    )
    detail["routed_requests"] = int(route_mask.sum()) if r.enabled else 0
    detail["routing_rule"] = (
        f"use_case in [{', '.join(r.use_cases)}] and input_tokens < {r.max_input_tokens:,} "
        f"-> {r.cheap_model}"
    )

    def _route() -> None:
        if r.cheap_model not in pricing.models:
            raise ValueError(f"routing.cheap_model '{r.cheap_model}' is not in pricing.yaml")
        s.loc[route_mask, "model"] = r.cheap_model

    step(
        "Model routing",
        r.enabled,
        f"{detail['routing_rule']}; resolution rate {r.resolution_rate_change_pts:+g} pts",
        _route,
    )

    rr = wi.retries

    def _retries() -> None:
        s["retries"] = s["retries"] * (1 - rr.reduction_pct / 100)

    step("Retry reduction", rr.enabled, f"retries reduced {rr.reduction_pct:g}%", _retries)
    detail["final_cost"] = float(current)
    return pd.DataFrame(rows), detail


def analyze(
    data: pd.DataFrame | Validated,
    pricing: Pricing,
    whatif_cfg: WhatIf,
    thresholds: Thresholds | None = None,
) -> ModuleResult:
    th = thresholds or Thresholds()
    cfg = th.outcomes
    v = data if isinstance(data, Validated) else validate_frame(data, LLM_REQUESTS)
    res = ModuleResult(
        module="outcomes",
        title="Cost per outcome",
        question="What does each successful result cost, by use case and model?",
        notes=list(v.notes),
    )
    df = v.df.copy()
    if df.empty:
        res.skipped = "The request log is empty, so cost per outcome cannot be measured."
        res.metrics = {"requests": 0, "total_cost_monthly": 0.0, "whatif_savings_monthly": 0.0}
        return res

    df["retries"] = df["retries"].astype(float).fillna(0)
    df["cached_tokens"] = df["cached_tokens"].astype(float).fillna(0)
    computed = token_cost(df, pricing, replay_retries=cfg.retry_replays_full_request)
    unpriced = df["cost_usd"].isna() & computed.isna()
    if unpriced.any():
        models = sorted(df.loc[unpriced, "model"].unique())
        res.notes.append(
            f"llm_requests: {int(unpriced.sum())} request(s) for model(s) not in pricing.yaml "
            f"({', '.join(models)}) have no cost_usd and were excluded from cost figures"
        )
    df["cost"] = df["cost_usd"].fillna(computed)
    df["cost_source"] = np.where(df["cost_usd"].notna(), "log", "computed")
    per_attempt = token_cost(df, pricing, replay_retries=False)
    df["retry_cost"] = (
        (per_attempt * df["retries"]).fillna(0) if cfg.retry_replays_full_request else 0.0
    )
    df = df[df["cost"].notna()]
    if df.empty:
        res.skipped = (
            "No request could be costed: add the models to pricing.yaml or a cost_usd column."
        )
        res.metrics = {"requests": 0, "total_cost_monthly": 0.0, "whatif_savings_monthly": 0.0}
        return res

    ts = df["timestamp"].dropna()
    missing_ts = int(df["timestamp"].isna().sum())
    if missing_ts:
        res.notes.append(
            f"llm_requests: {missing_ts} request(s) have no timestamp; they are costed but do "
            "not affect the observed time window"
        )
    if len(ts) >= 2:
        window_days = max((ts.max() - ts.min()).total_seconds() / 86400.0, 1.0)
    else:
        window_days = DAYS_PER_MONTH
        res.notes.append(
            "llm_requests: fewer than two timestamps, so the log is assumed to cover one month"
        )
    scale = DAYS_PER_MONTH / window_days

    success = list(cfg.success_outcomes)
    by_uc = _cost_per_success(df, ["use_case"], success)
    by_uc_model = _cost_per_success(df, ["use_case", "model"], success)
    outcome_mix = (
        df.groupby(["use_case", "outcome"], observed=True)
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )

    total = float(df["cost"].sum())
    successes = int(df["outcome"].isin(success).sum())
    wi_table, wi_detail = what_if(df, pricing, whatif_cfg, cfg.retry_replays_full_request)
    wi_table["saving_monthly"] = wi_table["saving"] * scale
    savings_m = float(wi_table["saving_monthly"].sum())

    res.metrics = {
        "requests": int(len(df)),
        "window_days": window_days,
        "monthly_scale_factor": scale,
        "total_cost_observed": total,
        "total_cost_monthly": total * scale,
        "successes": successes,
        "cost_per_success_overall": total / successes if successes else None,
        "whatif_savings_monthly": savings_m,
        "whatif_baseline_monthly": wi_detail["baseline_cost"] * scale,
        "cost_from_log_share": float((df["cost_source"] == "log").mean()),
        "pricing_illustrative": pricing.illustrative,
    }
    res.tables = {
        "by_use_case": by_uc,
        "by_use_case_model": by_uc_model,
        "outcome_mix": outcome_mix,
        "what_if": wi_table,
    }
    res.charts = {"by_use_case": by_uc, "what_if": wi_table}

    res.calcs += [
        Calc(
            id="outcomes-cost",
            title="Request cost",
            formula=(
                "cost_usd from the log when present; otherwise "
                "[(input - cached) x input_price + cached x cached_price + output x output_price]"
                " / 1,000,000" + (" x (1 + retries)" if cfg.retry_replays_full_request else "")
            ),
            result=f"{fmt_usd(total, 2)} over {window_days:.1f} days ({fmt_usd(total * scale)}/mo)",
            inputs={
                "pricing as_of": str(pricing.as_of),
                "prices illustrative": pricing.illustrative,
                "share costed from log": fmt_pct(res.metrics["cost_from_log_share"]),
            },
            config_keys=["pricing.yaml", "outcomes.retry_replays_full_request"],
            caveat="Token prices are illustrative unless you have replaced them in pricing.yaml.",
        ),
        Calc(
            id="outcomes-cost-per-success",
            title="Cost per successful outcome",
            formula=(
                "total cost of ALL requests in the slice (including failed, escalated and "
                f"abandoned ones) / number of requests with outcome in [{', '.join(success)}]"
            ),
            result=(
                f"overall {fmt_usd(res.metrics['cost_per_success_overall'] or float('nan'), 3)} "
                "per success"
            ),
            config_keys=["outcomes.success_outcomes"],
            caveat=(
                "An escalated request may still have created value (a better-informed human). "
                "Cost per success measures efficiency, not total value delivered, and excludes "
                "the human cost of handling escalations."
            ),
        ),
        Calc(
            id="outcomes-whatif",
            title="What-if savings",
            formula=(
                "Levers applied in order caching -> trimming -> routing -> retries; each saving "
                "is the cost before the lever minus the cost after it, scaled to a month. "
                "Uses token-based costs for every request with a priced model."
            ),
            result="; ".join(
                f"{r.lever}: {fmt_usd(r.saving_monthly)}/mo" for r in wi_table.itertuples()
            ),
            inputs={"routed requests": wi_detail["routed_requests"]},
            config_keys=["whatif.yaml"],
            caveat=(
                "These are estimates under stated assumptions, not measured savings. Routing "
                "assumes the cheaper model handles the routed requests at a resolution rate "
                f"{whatif_cfg.routing.resolution_rate_change_pts:+g} pts different; validate "
                "with an A/B test before switching."
            ),
        ),
    ]

    # Hot spot: a use case costing far more per success than the others.
    valid = by_uc[by_uc["cost_per_success"].notna()]
    if len(valid) >= 2:
        for r in valid.itertuples():
            others = valid.loc[valid["use_case"] != r.use_case, "cost_per_success"]
            ratio = r.cost_per_success / others.median()
            if ratio >= cfg.hotspot_ratio:
                retry_share = r.retry_cost / r.total_cost if r.total_cost else 0
                res.findings.append(
                    Finding(
                        id=f"outcomes-hotspot-{slug(r.use_case)}",
                        module="outcomes",
                        kind="llm_hotspot",
                        severity="red",
                        title=f"{r.use_case} costs {ratio:.1f}x more per resolved outcome",
                        detail=(
                            f"{fmt_usd(r.cost_per_success, 3)} per success vs a median of "
                            f"{fmt_usd(others.median(), 3)} for other use cases. Success rate "
                            f"{fmt_pct(r.success_rate)}, {r.avg_retries:.1f} retries per request; "
                            f"retries account for {fmt_pct(retry_share)} of its spend."
                        ),
                        action=(
                            "Find out why requests are retried (timeouts, malformed output, "
                            "rate limits) and fix the cause; review whether this use case is "
                            "ready for production."
                        ),
                        monthly_impact_usd=float(r.retry_cost * scale),
                        impact_type="opportunity",
                        effort=th.effort.get("llm_hotspot", "medium"),
                        calc_ref="outcomes-cost-per-success",
                        counted_in_headline=False,  # overlaps with the retry-reduction lever
                        evidence={
                            "use_case": r.use_case,
                            "cost_per_success": float(r.cost_per_success),
                            "ratio_to_median": float(ratio),
                            "avg_retries": float(r.avg_retries),
                        },
                    )
                )

    top_retry_uc = by_uc.sort_values("retry_cost", ascending=False).head(1)
    retry_total = float(by_uc["retry_cost"].sum())
    lever_meta = {
        "Prompt caching": (
            "llm_caching",
            "Turn on prompt caching for repeated system prompts and context.",
        ),
        "Prompt trimming": ("llm_trimming", "Trim boilerplate and unused context from prompts."),
        "Model routing": (
            "llm_routing",
            "Route simple requests to the cheaper model after an A/B test confirms quality.",
        ),
        "Retry reduction": ("llm_retries", "Fix the causes of retries (timeouts, invalid output)."),
    }
    for row in wi_table.itertuples():
        if not row.enabled or row.saving_monthly <= 0:
            continue
        kind, action = lever_meta[row.lever]
        detail = f"Assumption: {row.assumption}."
        if row.lever == "Retry reduction" and len(top_retry_uc) and retry_total > 0:
            u = top_retry_uc.iloc[0]
            detail += (
                f" {fmt_pct(u['retry_cost'] / retry_total)} of retry spend is in {u['use_case']}."
            )
            action = f"Fix the causes of retries, starting with {u['use_case']}."
        res.findings.append(
            Finding(
                id=f"outcomes-lever-{slug(row.lever)}",
                module="outcomes",
                kind=kind,
                severity="amber",
                title=f"{row.lever}: estimated saving",
                detail=detail,
                action=action,
                monthly_impact_usd=float(row.saving_monthly),
                impact_type="opportunity",
                effort=th.effort.get(kind, "medium"),
                calc_ref="outcomes-whatif",
            )
        )
    return res

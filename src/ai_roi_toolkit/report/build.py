"""Assemble module results into the HTML, Markdown and JSON outputs."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from jinja2 import Environment, PackageLoader, select_autoescape

from .. import __version__
from ..config import Pricing, Thresholds
from ..findings import (
    IMPACT_LABEL,
    Calc,
    Finding,
    ModuleResult,
    fmt_pct,
    fmt_usd,
    rank_actions,
)
from ..model.business_case import format_param
from . import charts as ch
from .summary import FindingOut, Headline, InputFile, ModuleOut, Summary

AUDIT_MODULES = ("seats", "gpu", "outcomes", "rates")
MODEL_MODULES = ("business_case", "hitl")

CAVEATS = [
    "Activity is not value. A seat used every day may still create little value; an idle seat "
    "is a strong signal, an active one is not proof of return.",
    "Seat savings arrive at renewal or true-down dates, not the day a seat is removed.",
    "GPU utilisation from nvidia-smi measures time busy, not work done. Treat the unused-capacity "
    "figure as a ceiling; the headline uses only fully idle hours.",
    "Token prices in pricing.yaml are illustrative until you replace them. LLM what-if savings "
    "are estimates under the assumptions shown, not measured results.",
    "Cost per outcome excludes the human cost of handling escalations and the value of "
    "partially helpful answers.",
    "A vendor markup can buy real things (UI, SSO, data residency, support). It is a question "
    "to ask, not proof of waste.",
    "Business-case outputs are only as good as their assumptions; the kill criteria show how far "
    "each one can move before the case fails.",
]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def clean(o: Any) -> Any:
    """Make a value JSON-serialisable: numpy -> python, NaN -> None."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [clean(v) for v in o]
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, float | np.floating):
        f = float(o)
        return None if math.isnan(f) or math.isinf(f) else round(f, 6)
    if isinstance(o, dt.date | pd.Timestamp):
        return o.isoformat()
    if o is pd.NA:
        return None
    return o


def headline(findings: list[Finding]) -> Headline:
    def total(kind: str) -> float:
        return float(
            sum(
                f.monthly_impact_usd
                for f in findings
                if f.counted_in_headline and f.impact_type == kind
            )
        )

    # Round the parts first so the total always equals the sum of what is printed.
    rec, sunk, opp = (round(total(k), 2) for k in ("recoverable", "sunk", "opportunity"))
    return Headline(
        recoverable_monthly_usd=rec,
        sunk_idle_monthly_usd=sunk,
        optimization_opportunity_monthly_usd=opp,
        total_identified_monthly_usd=round(rec + sunk + opp, 2),
        recoverable_annual_usd=round(rec * 12, 2),
    )


@dataclass
class Table:
    title: str
    headers: list[str]
    rows: list[list[str]]
    note: str = ""
    numeric: list[bool] = field(default_factory=list)


@dataclass
class Chart:
    id: str
    title: str
    svg: str
    png_name: str
    png: bytes
    caption: str = ""


def _table(title: str, df: pd.DataFrame, cols: dict[str, tuple[str, Any]], note: str = "") -> Table:
    headers = [label for label, _ in cols.values()]
    rows = []
    for _, r in df.iterrows():
        row = []
        for key, (_, f) in cols.items():
            v = r.get(key)
            row.append(
                f(v)
                if f
                else ("" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v))
            )
        rows.append(row)
    numeric = [f is not None for _, f in cols.values()]
    return Table(title, headers, rows, note, numeric)


_int = lambda v: f"{int(v):,}" if pd.notna(v) else ""  # noqa: E731
_usd0 = lambda v: fmt_usd(v)  # noqa: E731
_usd2 = lambda v: fmt_usd(v, 2)  # noqa: E731
_usd3 = lambda v: fmt_usd(v, 3)  # noqa: E731
_pct = lambda v: fmt_pct(v)  # noqa: E731
_num1 = lambda v: f"{v:,.1f}" if pd.notna(v) else "n/a"  # noqa: E731
_x = lambda v: f"{v:.1f}x" if pd.notna(v) else "n/a"  # noqa: E731


def _module_view(r: ModuleResult, th: Thresholds) -> dict:
    """Tables and charts for one module."""
    tables: list[Table] = []
    charts: list[Chart] = []
    m = r.metrics

    def add_chart(cid: str, title: str, fig, caption: str = "") -> None:  # noqa: ANN001
        svg, png = ch.render(fig)
        charts.append(Chart(cid, title, svg, f"{cid}.png", png, caption))

    if r.skipped:
        return {"tables": tables, "charts": charts}

    if r.module == "seats":
        add_chart(
            "seats-funnel",
            "Adoption funnel",
            ch.seat_funnel(r.charts["funnel"]),
            "Each bar is a share of paid seats. The gap between Paid and Active is the "
            "reclaimable spend.",
        )
        tables.append(
            _table(
                "Seats by product",
                r.tables["by_product"].sort_values("idle_cost_monthly", ascending=False),
                {
                    "product": ("Product", None),
                    "paid_seats": ("Paid", _int),
                    "active_seats": ("Active", _int),
                    "inactive": ("Inactive", _int),
                    "light": ("Light", _int),
                    "regular": ("Regular", _int),
                    "power": ("Power", _int),
                    "inactive_share": ("Inactive %", _pct),
                    "monthly_cost": ("Spend /mo", _usd0),
                    "idle_cost_monthly": ("Idle /mo", _usd0),
                },
            )
        )
        d = r.tables["by_product_department"]
        d = d[d["paid_seats"] >= th.seats.hotspot_min_seats].sort_values(
            "inactive_share", ascending=False
        )
        tables.append(
            _table(
                "Lowest adoption: product x department (10 worst)",
                d.head(10),
                {
                    "product": ("Product", None),
                    "department": ("Department", None),
                    "paid_seats": ("Paid", _int),
                    "inactive": ("Inactive", _int),
                    "inactive_share": ("Inactive %", _pct),
                    "idle_cost_monthly": ("Idle /mo", _usd0),
                },
                f"Groups with fewer than {th.seats.hotspot_min_seats} seats are not shown.",
            )
        )
    elif r.module == "gpu":
        add_chart(
            "gpu-heatmap",
            "When is the fleet idle?",
            ch.gpu_heatmap(r.charts["heatmap"]),
            f"Times shown in {th.gpu.off_hours.timezone}. Dark cells on nights and weekends are "
            "candidates for scheduled shutdown (on-demand) or for moving batch work (reserved).",
        )
        if m.get("sm_available"):
            add_chart(
                "gpu-efficiency",
                "Busy is not the same as efficient",
                ch.gpu_efficiency(
                    r.charts["per_gpu"], th.gpu.busy_util_pct, th.gpu.inefficient_sm_pct
                ),
                "nvidia-smi utilisation is the share of time any kernel is running. SM active "
                "is the share of the GPU's compute units doing work. Points in the shaded corner "
                "look busy but leave most of the chip idle.",
            )
        g = r.tables["per_gpu"].copy()
        scale = m["monthly_scale_factor"]
        g["idle_hour_cost_m"] = g["idle_hour_cost"] * scale
        g["flags"] = [
            ", ".join(
                x
                for x in (
                    "busy-inefficient" if row.inefficient else "",
                    f"idle {row.offhours_pattern}" if row.offhours_idle else "",
                    "idle 24/7" if row.always_idle else "",
                )
                if x
            )
            for row in g.itertuples()
        ]
        tables.append(
            _table(
                "Per-GPU view",
                g.sort_values("idle_hour_cost_m", ascending=False),
                {
                    "gpu_id": ("GPU", None),
                    "workload_type": ("Workload", None),
                    "pricing_model": ("Pricing", None),
                    "mean_util_allocated": ("Util %", _num1),
                    "mean_sm_allocated": ("SM %", _num1),
                    "status": ("Band", None),
                    "offhours_idle_share": ("Off-hrs idle", _pct),
                    "idle_hour_cost_m": ("Idle $/mo", _usd0),
                    "flags": ("Flags", None),
                },
                "Util % and SM % are time-weighted averages while allocated. Band uses the "
                "per-workload thresholds in thresholds.yaml.",
            )
        )
    elif r.module == "outcomes":
        by = r.tables["by_use_case"]
        hot = {f.evidence.get("use_case") for f in r.findings if f.kind == "llm_hotspot"}
        add_chart(
            "outcomes-cost-per-success",
            "Cost per successful outcome",
            ch.cost_per_success(by, hot),
            "Failed, escalated and abandoned requests still cost money, so they are included "
            "in the numerator.",
        )
        add_chart(
            "outcomes-whatif",
            "What-if levers",
            ch.what_if_waterfall(r.tables["what_if"], m["whatif_baseline_monthly"]),
        )
        scale = m["monthly_scale_factor"]
        by = by.assign(total_cost_m=by["total_cost"] * scale)
        tables.append(
            _table(
                "Cost per outcome by use case",
                by.sort_values("cost_per_success", ascending=False),
                {
                    "use_case": ("Use case", None),
                    "requests": ("Requests", _int),
                    "success_rate": ("Success rate", _pct),
                    "avg_retries": ("Retries/req", _num1),
                    "total_cost_m": ("Cost /mo", _usd0),
                    "cost_per_request": ("$/request", _usd3),
                    "cost_per_success": ("$/success", _usd3),
                },
            )
        )
        tables.append(
            _table(
                "By use case and model",
                r.tables["by_use_case_model"].sort_values("cost_per_success", ascending=False),
                {
                    "use_case": ("Use case", None),
                    "model": ("Model", None),
                    "requests": ("Requests", _int),
                    "success_rate": ("Success rate", _pct),
                    "cost_per_success": ("$/success", _usd3),
                },
            )
        )
        tables.append(
            _table(
                "What-if assumptions and estimated savings",
                r.tables["what_if"],
                {
                    "lever": ("Lever", None),
                    "assumption": ("Assumption (edit in whatif.yaml)", None),
                    "saving_monthly": ("Saving /mo", _usd0),
                },
                "Levers are applied in order, each to the result of the previous one.",
            )
        )
    elif r.module == "rates":
        bv = r.tables["by_vendor"]
        if len(bv):
            add_chart(
                "rates-markup",
                "Markup over list price",
                ch.markup_bars(bv, th.rates.acceptable_markup),
                "1.0x = the provider's list price for the same model and tokens.",
            )
            tables.append(
                _table(
                    "Effective rate by vendor",
                    bv,
                    {
                        "vendor": ("Vendor", None),
                        "channel": ("Channel", None),
                        "underlying_model": ("Model", None),
                        "amount_monthly": ("Spend /mo", _usd0),
                        "effective_per_1m": ("Paid $/1M", _usd2),
                        "list_per_1m": ("List $/1M", _usd2),
                        "markup": ("Markup", _x),
                        "excess_monthly": ("Above acceptable /mo", _usd0),
                    },
                )
            )
        if len(r.tables["unverifiable"]):
            tables.append(
                _table(
                    "Spend that cannot be checked",
                    r.tables["unverifiable"],
                    {
                        "vendor": ("Vendor", None),
                        "channel": ("Channel", None),
                        "unverifiable_reason": ("Why", None),
                        "amount_monthly": ("Spend /mo", _usd0),
                    },
                )
            )
    elif r.module == "business_case":
        add_chart(
            "bc-cashflow",
            "Cash flow",
            ch.cash_flow(r.charts["cash_flows"], m["payback_month"]),
        )
        add_chart(
            "bc-tornado",
            "Sensitivity",
            ch.tornado(r.charts["tornado"], format_param),
            "Each bar shows NPV with one assumption at its low or high value and everything "
            "else at base.",
        )
        k = r.tables["kill_criteria"].copy()
        k["base_fmt"] = [
            format_param(p, v) for p, v in zip(k["param"], k["base_value"], strict=True)
        ]
        k["kill_fmt"] = [
            (f"{'falls below' if d == 'below' else 'rises above'} {format_param(p, v)}")
            if v is not None and not (isinstance(v, float) and np.isnan(v))
            else "n/a"
            for p, v, d in zip(k["param"], k["threshold"], k["direction"], strict=True)
        ]
        tables.append(
            _table(
                "Kill criteria: the project goes NPV-negative if...",
                k,
                {
                    "label": ("Assumption", None),
                    "base_fmt": ("Base case", None),
                    "kill_fmt": ("NPV < 0 if it", None),
                    "note": ("Margin of safety", None),
                },
                "Each threshold holds every other assumption at its base value.",
            )
        )
    elif r.module == "hitl":
        add_chart(
            "hitl-curve",
            "Threshold U-curve",
            ch.hitl_curve(r.charts["sweep"], r.charts["recommended"]),
        )
        s = r.tables["sweep"]
        best = r.metrics["recommended_threshold"]
        pick = s[(np.isclose((s["threshold"] * 100) % 5, 0)) | np.isclose(s["threshold"], best)]
        pick = pick.assign(
            mark=["<- lowest total" if np.isclose(t, best) else "" for t in pick["threshold"]]
        )
        tables.append(
            _table(
                "Threshold sweep (every 0.05)",
                pick,
                {
                    "threshold": ("Threshold", lambda v: f"{v:.2f}"),
                    "review_share": ("Reviewed", _pct),
                    "reviewers_needed": ("Reviewers", _int),
                    "undetected_errors_per_day": ("Errors/day", _num1),
                    "review_cost_monthly": ("Review /mo", _usd0),
                    "error_cost_monthly": ("Errors /mo", _usd0),
                    "total_cost_monthly": ("Total /mo", _usd0),
                    "mark": ("", None),
                },
            )
        )
    return {"tables": tables, "charts": charts}


def build(
    results: dict[str, ModuleResult],
    out_dir: Path,
    *,
    organization: str,
    thresholds: Thresholds,
    pricing: Pricing | None = None,
    inputs: list[InputFile] | None = None,
    formats: tuple[str, ...] = ("html", "md", "json"),
    generated_at: dt.datetime | None = None,
) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    now = generated_at or dt.datetime.now(dt.UTC).replace(microsecond=0)
    findings = [f for k in AUDIT_MODULES if k in results for f in results[k].findings]
    head = headline(findings)
    top = rank_actions(findings, 3)
    no_dollar = [f for f in findings if f.impact_type == "none" and f.severity in ("red", "amber")]
    calcs: list[Calc] = [c for r in results.values() for c in r.calcs]
    views = {k: _module_view(r, thresholds) for k, r in results.items()}
    data_notes = [n for r in results.values() for n in r.notes]

    pricing_banner = None
    if pricing is not None and any(k in results for k in ("outcomes", "rates")):
        age = pricing.age_days(now.date())
        parts = []
        if pricing.illustrative:
            parts.append(
                "Token prices are ILLUSTRATIVE placeholders (pricing.yaml has illustrative: "
                "true). Replace them with your vendors' current list prices."
            )
        if age > thresholds.rates.pricing_stale_days:
            parts.append(f"Price list is {age} days old (as of {pricing.as_of}).")
        pricing_banner = " ".join(parts) or None

    ctx = {
        "org": organization,
        "generated": now.strftime("%d %B %Y %H:%M UTC"),
        "version": __version__,
        "head": head,
        "top": top,
        "no_dollar": no_dollar,
        "findings": findings,
        "results": results,
        "views": views,
        "audit_keys": [k for k in AUDIT_MODULES if k in results],
        "model_keys": [k for k in MODEL_MODULES if k in results],
        "calcs": calcs,
        "data_notes": data_notes,
        "caveats": CAVEATS,
        "pricing_banner": pricing_banner,
        "impact_label": IMPACT_LABEL,
        "fmt_usd": fmt_usd,
        "fmt_pct": fmt_pct,
        "thresholds": thresholds,
        "bc_fmt": format_param,
    }
    paths: dict[str, Path] = {}
    env = Environment(
        loader=PackageLoader("ai_roi_toolkit", "report/templates"),
        autoescape=select_autoescape(["html", "j2"], default_for_string=False),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    if "html" in formats:
        p = out_dir / "report.html"
        p.write_text(env.get_template("report.html.j2").render(**ctx), encoding="utf-8")
        paths["html"] = p
    if "md" in formats:
        chart_dir = out_dir / "charts"
        chart_dir.mkdir(exist_ok=True)
        for v in views.values():
            for c in v["charts"]:
                (chart_dir / c.png_name).write_bytes(c.png)
        md_env = Environment(
            loader=PackageLoader("ai_roi_toolkit", "report/templates"),
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        p = out_dir / "report.md"
        p.write_text(md_env.get_template("report.md.j2").render(**ctx), encoding="utf-8")
        paths["md"] = p
    if "json" in formats:
        summary = Summary(
            tool={"name": "ai-roi-toolkit", "version": __version__},
            generated_at=now.isoformat().replace("+00:00", "Z"),
            organization=organization,
            inputs=inputs or [],
            headline=head,
            top_actions=[f.id for f in top],
            findings=[
                FindingOut(**clean({k: getattr(f, k) for k in FindingOut.model_fields}))
                for f in findings
            ],
            modules={
                k: ModuleOut(
                    status="skipped" if r.skipped else "ran",
                    title=r.title,
                    question=r.question,
                    skipped_reason=r.skipped,
                    metrics=clean(r.metrics),
                    notes=r.notes,
                )
                for k, r in results.items()
            },
            caveats=CAVEATS,
        )
        p = out_dir / "summary.json"
        p.write_text(json.dumps(summary.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")
        paths["json"] = p
    return paths

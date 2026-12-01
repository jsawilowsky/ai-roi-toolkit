"""Static charts (matplotlib, Agg backend) rendered to inline SVG and PNG.

No JavaScript and no external assets, so the HTML report is a single file that
prints cleanly and opens offline.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.ticker import FuncFormatter, PercentFormatter  # noqa: E402

# Palette: categorical slots and one sequential blue ramp (light -> dark).
BLUE = "#257de0"
ORANGE = "#f47230"
AQUA = "#00b894"
GREY = "#9c9c9c"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e6e6e6"
CRITICAL = "#dc3c3d"
GOOD = "#0aac23"
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
ORDINAL = ["#84b9f3", "#338ced", "#2370cd", "#0f4a96"]

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Inter", "Helvetica Neue", "Arial", "DejaVu Sans"],
        "font.size": 10,
        "axes.edgecolor": GRID,
        "axes.labelcolor": INK_2,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.titlecolor": INK,
        "axes.titlelocation": "left",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": INK_2,
        "ytick.color": INK_2,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "legend.frameon": False,
        "svg.fonttype": "none",
        "figure.dpi": 100,
    }
)

usd = FuncFormatter(lambda x, _: f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}")


def _usd_short(x: float, _=None) -> str:  # noqa: ANN001
    a = abs(x)
    s = f"${a / 1e6:.1f}M" if a >= 1e6 else f"${a / 1e3:.0f}k" if a >= 1e3 else f"${a:,.0f}"
    return "-" + s if x < 0 else s


usd_short = FuncFormatter(_usd_short)


def render(fig: plt.Figure) -> tuple[str, bytes]:
    """Return (inline SVG markup, PNG bytes) and close the figure."""
    s = io.StringIO()
    fig.savefig(s, format="svg", bbox_inches="tight")
    svg = s.getvalue()
    svg = svg[svg.index("<svg") :]
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=144, bbox_inches="tight")
    plt.close(fig)
    return svg, b.getvalue()


def seat_funnel(funnel: pd.DataFrame) -> plt.Figure:
    f = funnel.sort_values("paid_seats")
    stages = [
        ("paid_seats", "Paid"),
        ("active_seats", "Active (1+ day)"),
        ("regular_plus", "Regular+ (5+ days)"),
        ("power", "Power (15+ days)"),
    ]
    fig, ax = plt.subplots(figsize=(10, 0.9 + 0.75 * len(f)))
    y = np.arange(len(f))
    h = 0.19
    for i, (col, label) in enumerate(stages):
        pos = y + (1.5 - i) * h
        ax.barh(pos, f[col], height=h - 0.02, color=ORDINAL[i], label=label)
        for p, v, paid in zip(pos, f[col], f["paid_seats"], strict=True):
            txt = f"{v:,.0f}" if col == "paid_seats" else f"{v:,.0f} ({v / paid:.0%})"
            ax.text(v, p, "  " + txt, va="center", fontsize=8, color=INK_2)
    ax.set_yticks(y, f["product"])
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, f["paid_seats"].max() * 1.25)
    ax.set_xlabel("Seats")
    ax.set_title("Adoption funnel by product")
    ax.legend(loc="lower right", fontsize=8, ncols=2)
    return fig


def gpu_heatmap(share: pd.DataFrame) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(10, 2.8))
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    im = ax.imshow(share.to_numpy(dtype=float), aspect="auto", cmap=cmap, vmin=0, vmax=1)
    ax.set_yticks(range(7), ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    ax.set_xticks(range(0, 24, 2), [f"{h:02d}" for h in range(0, 24, 2)])
    ax.set_xlabel("Hour of day")
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02, format=PercentFormatter(1.0))
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=8, colors=INK_2)
    ax.set_title("Share of GPU-hours idle (util < idle threshold), fleet-wide")
    return fig


def gpu_efficiency(per_gpu: pd.DataFrame, busy: float, sm_floor: float) -> plt.Figure:
    g = per_gpu.dropna(subset=["mean_util_allocated", "mean_sm_allocated"])
    fig, ax = plt.subplots(figsize=(10, 3.6))
    ax.axvspan(busy, 100, ymin=0, ymax=sm_floor / 100, color="#fbe3d6", lw=0, zorder=0)
    ax.text(
        (busy + 100) / 2,
        sm_floor - 3,
        "busy but\ninefficient",
        ha="center",
        va="top",
        fontsize=8,
        color=INK_2,
    )
    ax.plot([0, 100], [0, 100], color=GRID, lw=1, zorder=1)
    flagged = g["inefficient"]
    ax.scatter(
        g.loc[~flagged, "mean_util_allocated"],
        g.loc[~flagged, "mean_sm_allocated"],
        s=42,
        color=BLUE,
        edgecolor="white",
        linewidth=1.5,
        zorder=3,
        label="GPU",
    )
    ax.scatter(
        g.loc[flagged, "mean_util_allocated"],
        g.loc[flagged, "mean_sm_allocated"],
        s=60,
        color=ORANGE,
        edgecolor="white",
        linewidth=1.5,
        zorder=4,
        label="Flagged",
    )
    if flagged.any():
        f = g[flagged]
        ax.annotate(
            ", ".join(f["gpu_id"]),
            (f["mean_util_allocated"].mean(), f["mean_sm_allocated"].mean()),
            xytext=(-10, 0),
            textcoords="offset points",
            ha="right",
            va="center",
            fontsize=8,
            color=INK,
        )
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Average GPU utilisation while allocated (nvidia-smi, % of time busy)")
    ax.set_ylabel("Average SM active (%)")
    ax.set_title("Reported utilisation vs. compute actually in use")
    ax.legend(loc="upper left", fontsize=8)
    return fig


def cost_per_success(by_uc: pd.DataFrame, hot: set[str]) -> plt.Figure:
    d = by_uc.dropna(subset=["cost_per_success"]).sort_values("cost_per_success")
    fig, ax = plt.subplots(figsize=(10, 0.8 + 0.45 * len(d)))
    colors = [ORANGE if u in hot else BLUE for u in d["use_case"]]
    ax.barh(d["use_case"], d["cost_per_success"], color=colors, height=0.6)
    for i, (v, u) in enumerate(zip(d["cost_per_success"], d["use_case"], strict=True)):
        med = d.loc[d["use_case"] != u, "cost_per_success"].median()
        lab = f"  ${v:,.3f}" + (f"  ({v / med:.1f}x the median of the others)" if u in hot else "")
        ax.text(v, i, lab, va="center", fontsize=8, color=INK)
    ax.set_xlim(0, d["cost_per_success"].max() * 1.45)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"${x:,.2f}"))
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Cost per successful outcome (all request costs / successes)")
    ax.set_title("Cost per successful outcome by use case")
    return fig


def what_if_waterfall(wi: pd.DataFrame, baseline: float) -> plt.Figure:
    d = wi[wi["enabled"]]
    labels = ["Current"] + d["lever"].tolist() + ["After all levers"]
    fig, ax = plt.subplots(figsize=(10, 3.2))
    ax.bar(0, baseline, color=GREY, width=0.6)
    level = baseline
    for i, s in enumerate(d["saving_monthly"], start=1):
        ax.bar(i, -s, bottom=level, color=AQUA, width=0.6)
        ax.text(i, level + baseline * 0.02, f"-{_usd_short(s)}", ha="center", fontsize=8, color=INK)
        level -= s
    ax.bar(len(labels) - 1, level, color=BLUE, width=0.6)
    ax.text(0, baseline * 1.02, _usd_short(baseline), ha="center", fontsize=8, color=INK)
    ax.text(
        len(labels) - 1, level * 1.02 + baseline * 0.02, _usd_short(level), ha="center", fontsize=8
    )
    ax.set_xticks(range(len(labels)), labels, fontsize=8)
    ax.yaxis.set_major_formatter(usd_short)
    ax.grid(axis="x", visible=False)
    ax.set_ylim(0, baseline * 1.15)
    ax.set_title("Monthly LLM cost: estimated effect of each lever (applied in order)")
    return fig


def markup_bars(by_vendor: pd.DataFrame, acceptable: float) -> plt.Figure:
    d = by_vendor.sort_values("markup")
    fig, ax = plt.subplots(figsize=(10, 0.9 + 0.5 * len(d)))
    names = [f"{v} ({c})" for v, c in zip(d["vendor"], d["channel"], strict=True)]
    colors = [ORANGE if m > acceptable else BLUE for m in d["markup"]]
    ax.barh(names, d["markup"], color=colors, height=0.6)
    for i, m in enumerate(d["markup"]):
        ax.text(m, i, f"  {m:.1f}x", va="center", fontsize=8, color=INK)
    ax.axvline(1.0, color=INK_2, lw=1)
    ax.axvline(acceptable, color=INK_2, lw=1, ls="--")
    ax.text(acceptable, len(d) - 0.4, f" acceptable {acceptable:g}x", fontsize=8, color=INK_2)
    ax.set_xlim(0, max(d["markup"].max() * 1.15, acceptable * 1.5))
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Effective price / list price for the same model and tokens")
    ax.set_title("Markup over list price by vendor")
    return fig


def cash_flow(cf: pd.DataFrame, payback: int | None) -> plt.Figure:
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 4.6), sharex=True, height_ratios=[1, 1])
    colors = [CRITICAL if v < 0 else BLUE for v in cf["net"]]
    a1.bar(cf["month"], cf["net"], color=colors, width=0.75)
    a1.axhline(0, color=INK_2, lw=0.8)
    a1.yaxis.set_major_formatter(usd_short)
    a1.set_title("Monthly net cash flow")
    a1.grid(axis="x", visible=False)
    a2.plot(cf["month"], cf["cumulative"], color=BLUE, lw=2, label="Cumulative")
    a2.plot(
        cf["month"], cf["cumulative_discounted"], color=ORANGE, lw=2, label="Cumulative, discounted"
    )
    a2.axhline(0, color=INK_2, lw=0.8)
    if payback is not None:
        a2.axvline(payback, color=INK_2, lw=1, ls="--")
        a2.text(payback, a2.get_ylim()[1] * 0.85, f" payback month {payback}", fontsize=8)
    a2.yaxis.set_major_formatter(usd_short)
    a2.set_xlabel("Month")
    a2.set_title("Cumulative cash flow")
    a2.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    return fig


def tornado(tor: pd.DataFrame, fmt) -> plt.Figure:  # noqa: ANN001
    d = tor.head(10).iloc[::-1]
    base = float(tor["base_npv"].iloc[0])
    fig, ax = plt.subplots(figsize=(10, 0.9 + 0.42 * len(d)))
    for i, r in enumerate(d.itertuples()):
        ax.barh(i, r.npv_low - base, left=base, color=ORANGE, height=0.6)
        ax.barh(i, r.npv_high - base, left=base, color=BLUE, height=0.6)
    ax.axvline(base, color=INK, lw=1)
    ax.axvline(0, color=CRITICAL, lw=1, ls="--")
    labels = [
        f"{r.label}  ({fmt(r.param, r.low_value)} / {fmt(r.param, r.high_value)})"
        for r in d.itertuples()
    ]
    ax.set_yticks(range(len(d)), labels, fontsize=8)
    ax.xaxis.set_major_formatter(usd_short)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("NPV (base case line; dashed = break-even)")
    ax.set_title("What moves NPV most (low value = orange, high value = blue)")
    return fig


def hitl_curve(sweep: pd.DataFrame, best: float) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(10, 3.4))
    ax.plot(sweep["threshold"], sweep["review_cost_monthly"], color=BLUE, lw=2, label="Review cost")
    ax.plot(sweep["threshold"], sweep["error_cost_monthly"], color=ORANGE, lw=2, label="Error cost")
    ax.plot(sweep["threshold"], sweep["total_cost_monthly"], color=INK, lw=2.5, label="Total")
    row = sweep.loc[(sweep["threshold"] - best).abs().idxmin()]
    ax.scatter([best], [row["total_cost_monthly"]], s=60, color=INK, edgecolor="white", zorder=5)
    ax.annotate(
        f"lowest total: t = {best:.2f}\n{_usd_short(row['total_cost_monthly'])}/mo, "
        f"{int(row['reviewers_needed'])} reviewers",
        (best, row["total_cost_monthly"]),
        xytext=(0, 28),
        textcoords="offset points",
        ha="center",
        fontsize=8,
    )
    ax.yaxis.set_major_formatter(usd_short)
    ax.set_ylim(0, sweep["total_cost_monthly"].max() * 1.1)
    ax.set_xlabel("Auto-approve threshold (items below it go to a human)")
    ax.set_title("Monthly cost of review vs. undetected errors")
    ax.legend(loc="upper left", fontsize=8)
    return fig

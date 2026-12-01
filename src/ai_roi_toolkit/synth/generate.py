"""Seeded synthetic data for a fictional 2,000-person company.

Exemplar Widgets Inc. does not exist. Every row is generated here from a fixed seed,
so the demo report is reproducible. Planted findings (asserted in tests/test_synth.py):

* Legal: 38% of M365 Copilot seats inactive.
* 4 reserved training GPUs (node gpu-a, GPUs 4-7) idle every weekend.
* 2 inference GPUs (gpu-b-0, gpu-b-1) "busy but inefficient": high util, low SM activity.
* 8 on-demand dev GPUs (node gpu-d) left running, idle, every night and weekend.
* 2 committed GPUs never allocated.
* Use case "claims-triage" costs ~5x the others per resolved outcome, because of retries.
* Marketing buys a mid-tier model through a wrapper app at ~8x list price; one vendor
  reports no usage at all.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

COMPANY = "Exemplar Widgets Inc. (fictional)"
SEED = 42

DEPARTMENTS = {
    "Engineering": 520,
    "Sales": 300,
    "Customer Support": 280,
    "Operations": 250,
    "Marketing": 150,
    "Product": 140,
    "Finance": 120,
    "IT": 100,
    "HR": 80,
    "Legal": 60,
}
assert sum(DEPARTMENTS.values()) == 2000

# Illustrative monthly list prices for the synthetic company's contracts.
SEAT_COST = {
    "M365 Copilot": 30.0,
    "ChatGPT Enterprise": 60.0,
    "Claude Enterprise": 60.0,
    "GitHub Copilot": 39.0,
}
# Share of each department holding each product.
COVERAGE = {
    "M365 Copilot": {d: 0.55 for d in DEPARTMENTS} | {"Legal": 1.0, "Finance": 0.8},
    "GitHub Copilot": {"Engineering": 0.9, "Product": 0.2, "IT": 0.3},
    "ChatGPT Enterprise": {
        "Sales": 0.25,
        "Marketing": 0.4,
        "Operations": 0.15,
        "Customer Support": 0.2,
    },
    "Claude Enterprise": {"Engineering": 0.15, "Product": 0.3, "Finance": 0.2, "Legal": 0.3},
}
# Tier mix (inactive, light, regular, power) by product.
TIER_MIX = {
    "M365 Copilot": (0.18, 0.32, 0.32, 0.18),
    "GitHub Copilot": (0.08, 0.12, 0.35, 0.45),
    "ChatGPT Enterprise": (0.12, 0.28, 0.35, 0.25),
    "Claude Enterprise": (0.10, 0.25, 0.35, 0.30),
}
REF_DATE = pd.Timestamp("2026-10-31")


def _days_for_tier(rng: np.random.Generator, tier: int) -> int:
    lo, hi = [(0, 0), (1, 4), (5, 14), (15, 26)][tier]
    return int(rng.integers(lo, hi + 1))


def seats(rng: np.random.Generator) -> pd.DataFrame:
    users = []
    n = 0
    for dept, size in DEPARTMENTS.items():
        for _ in range(size):
            n += 1
            users.append((f"EW{n:05d}", dept))
    rows = []
    for product, cover in COVERAGE.items():
        for uid, dept in users:
            share = cover.get(dept, 0.0)
            if share < 1.0 and rng.random() >= share:
                continue
            rows.append({"user_id": uid, "department": dept, "product": product})
    df = pd.DataFrame(rows)
    tiers = np.empty(len(df), dtype=int)
    for product, mix in TIER_MIX.items():
        m = (df["product"] == product).to_numpy()
        tiers[m] = rng.choice(4, size=int(m.sum()), p=mix)
    # Planted: Legal M365 Copilot = exactly 38% inactive (23 of 60).
    legal = np.flatnonzero((df["product"] == "M365 Copilot") & (df["department"] == "Legal"))
    legal_inactive = set(rng.choice(legal, size=round(0.38 * len(legal)), replace=False))
    for i in legal:
        if i in legal_inactive:
            tiers[i] = 0
        elif tiers[i] == 0:
            tiers[i] = 1
    days = np.array([_days_for_tier(rng, t) for t in tiers])
    df["seat_cost_monthly"] = df["product"].map(SEAT_COST)
    df["active_days_30d"] = days
    df["prompts_30d"] = [int(d * rng.uniform(2, 25)) for d in days]
    last = []
    for d in days:
        if d > 0:
            last.append((REF_DATE - pd.Timedelta(days=int(rng.integers(0, 10)))).date())
        elif rng.random() < 0.3:
            last.append(None)  # never used
        else:
            last.append((REF_DATE - pd.Timedelta(days=int(rng.integers(31, 200)))).date())
    df["last_active_date"] = last
    # 25 purchased-but-unassigned M365 Copilot seats.
    spare = pd.DataFrame(
        {
            "user_id": [""] * 25,
            "department": [""] * 25,
            "product": ["M365 Copilot"] * 25,
            "seat_cost_monthly": [SEAT_COST["M365 Copilot"]] * 25,
            "active_days_30d": [0] * 25,
            "prompts_30d": [0] * 25,
            "last_active_date": [None] * 25,
        }
    )
    df = pd.concat([df, spare], ignore_index=True)
    cols = ["user_id", "department", "product", "seat_cost_monthly", "last_active_date"]
    return df[cols + ["active_days_30d", "prompts_30d"]]


GPU_START = pd.Timestamp("2026-10-01 00:00", tz="UTC")  # a Thursday
GPU_DAYS = 28
COST = {"on_demand": 4.10, "reserved": 2.60, "committed": 2.90}


def gpus(rng: np.random.Generator) -> pd.DataFrame:
    ts = pd.date_range(GPU_START, periods=GPU_DAYS * 96, freq="15min")
    hour = ts.hour.to_numpy() + ts.minute.to_numpy() / 60
    dow = ts.dayofweek.to_numpy()
    weekend = dow >= 5
    work = (~weekend) & (hour >= 9) & (hour < 18)
    diurnal = 0.5 + 0.5 * np.sin((hour - 8) / 24 * 2 * np.pi)  # peaks mid-afternoon
    n = len(ts)
    frames = []

    def add(gpu_id, node, workload, pricing, alloc, util, sm, dram):  # noqa: ANN001
        frames.append(
            pd.DataFrame(
                {
                    "timestamp": ts,
                    "gpu_id": gpu_id,
                    "node": node,
                    "workload_type": workload,
                    "allocated": alloc,
                    "gpu_util_pct": np.clip(util, 0, 100).round(1),
                    "sm_active_pct": np.clip(sm, 0, 100).round(1),
                    "dram_active_pct": np.clip(dram, 0, 100).round(1),
                    "hourly_cost": COST[pricing],
                    "pricing_model": pricing,
                }
            )
        )

    noise = lambda s: rng.normal(0, s, n)  # noqa: E731
    on = np.ones(n, dtype=bool)
    # Node A: reserved training. GPUs 0-3 run continuously; 4-7 weekdays only (planted).
    for i in range(8):
        weekdays_only = np.where(weekend, rng.uniform(0, 2, n), 82 + noise(6))
        u = 86 + noise(5) if i < 4 else weekdays_only
        add(f"gpu-a-{i}", "gpu-a", "training", "reserved", on, u, u * 0.72 + noise(3), u * 0.5)
    # Node B: reserved inference. GPUs 0-1 busy but inefficient (planted).
    for i in range(8):
        if i < 2:
            u = 90 + noise(3)
            sm = 24 + noise(4)
        else:
            u = 25 + 45 * diurnal + noise(5)
            sm = u * 0.75 + noise(3)
        add(f"gpu-b-{i}", "gpu-b", "inference", "reserved", on, u, sm, u * 0.4)
    # Node C: committed inference, lightly loaded; GPUs 6-7 never allocated (planted).
    for i in range(8):
        if i < 6:
            u = 10 + 30 * diurnal + noise(4)
            add(f"gpu-c-{i}", "gpu-c", "inference", "committed", on, u, u * 0.7, u * 0.4)
        else:
            z = rng.uniform(0, 0.5, n)
            add(f"gpu-c-{i}", "gpu-c", "unassigned", "committed", ~on, z, z, z)
    # Node D: on-demand dev, left running nights and weekends (planted).
    for i in range(8):
        u = np.where(work, 45 + noise(18), rng.uniform(0, 1.5, n))
        add(f"gpu-d-{i}", "gpu-d", "dev", "on_demand", on, u, u * 0.6, u * 0.3)
    df = pd.concat(frames, ignore_index=True)
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return df


USE_CASES = {
    # name: (model, requests, in_mean, out_mean, cached_share, resolve, escalate, fail, retry_mean)
    "customer-support-chat": ("mid-model", 72000, 6000, 400, 0.25, 0.78, 0.15, 0.04, 0.10),
    "contract-summary": ("large-model", 9000, 8000, 900, 0.10, 0.85, 0.10, 0.03, 0.15),
    "sales-email-draft": ("mid-model", 27000, 2500, 600, 0.05, 0.80, 0.00, 0.05, 0.10),
    "internal-search": ("small-model", 54000, 8000, 350, 0.30, 0.82, 0.05, 0.05, 0.05),
    "claims-triage": ("mid-model", 18000, 9000, 600, 0.00, 0.70, 0.12, 0.10, 1.50),
}


def requests(rng: np.random.Generator) -> pd.DataFrame:
    frames = []
    start = pd.Timestamp("2026-10-01", tz="UTC")
    secs = 30 * 86400
    for uc, (model, n, i_mu, o_mu, cs, pr, pe, pf, rmu) in USE_CASES.items():
        inp = np.maximum(50, rng.lognormal(np.log(i_mu), 0.6, n)).astype(int)
        out = np.maximum(10, rng.lognormal(np.log(o_mu), 0.5, n)).astype(int)
        cached = (inp * np.clip(rng.normal(cs, 0.05, n), 0, 0.9)).astype(int)
        retries = rng.poisson(rmu, n)
        p_ab = 1 - pr - pe - pf
        outcome = rng.choice(
            ["resolved", "escalated", "failed", "abandoned"], size=n, p=[pr, pe, pf, p_ab]
        )
        lat = rng.lognormal(np.log(1200 + inp * 0.15 + out * 12), 0.3, n) * (1 + retries)
        t = start + pd.to_timedelta(np.sort(rng.integers(0, secs, n)), unit="s")
        frames.append(
            pd.DataFrame(
                {
                    "timestamp": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "use_case": uc,
                    "model": model,
                    "input_tokens": inp,
                    "output_tokens": out,
                    "cached_tokens": cached,
                    "latency_ms": lat.round(0).astype(int),
                    "retries": retries,
                    "outcome": outcome,
                    "cost_usd": "",
                }
            )
        )
    df = pd.concat(frames, ignore_index=True).sort_values("timestamp", kind="stable")
    df.insert(0, "request_id", [f"req-{i:06d}" for i in range(1, len(df) + 1)])
    return df.reset_index(drop=True)


def invoices(rng: np.random.Generator) -> pd.DataFrame:
    # (vendor, channel, department, model, monthly input M tokens, output M tokens, markup)
    lines = [
        ("Direct API account", "direct", "Engineering", "mid-model", 2400, 520, 1.00),
        (
            "Northfield Cloud Marketplace (fictional)",
            "marketplace",
            "IT",
            "large-model",
            300,
            40,
            1.08,
        ),
        (
            "Brightline Reseller (fictional)",
            "reseller",
            "Customer Support",
            "small-model",
            900,
            150,
            1.22,
        ),
        ("Wordsmith Pro (fictional wrapper app)", "wrapper", "Marketing", "mid-model", 60, 22, 8.0),
        ("InsightDesk AI (fictional)", "wrapper", "Finance", None, None, None, None),
    ]
    from ..config import load_pricing

    prices = load_pricing().models
    rows = []
    k = 0
    for period in ("2026-08", "2026-09", "2026-10"):
        for vendor, ch, dept, model, i_m, o_m, mk in lines:
            k += 1
            if model is None:
                amount = 9500.0
                itok = otok = None
            else:
                jitter = rng.uniform(0.92, 1.08)
                itok, otok = i_m * 1e6 * jitter, o_m * 1e6 * jitter
                p = prices[model]
                lst = (itok * p.input_per_1m + otok * p.output_per_1m) / 1e6
                amount = round(lst * mk, 2)
            rows.append(
                {
                    "invoice_id": f"INV-{period.replace('-', '')}-{k:03d}",
                    "vendor": vendor,
                    "channel": ch,
                    "department": dept,
                    "underlying_model": model or "",
                    "period": period,
                    "amount_usd": amount,
                    "input_tokens": "" if itok is None else int(itok),
                    "output_tokens": "" if otok is None else int(otok),
                }
            )
    return pd.DataFrame(rows)


def generate(out_dir: Path, seed: int = SEED) -> dict[str, Path]:
    """Write the four demo CSVs to out_dir and return their paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    files = {
        "seats": seats(rng),
        "gpu_metrics": gpus(rng),
        "llm_requests": requests(rng),
        "invoices": invoices(rng),
    }
    paths = {}
    for name, df in files.items():
        p = out_dir / f"{name}.csv"
        df.to_csv(p, index=False)
        paths[name] = p
    return paths

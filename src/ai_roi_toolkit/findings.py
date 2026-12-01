"""Shared result types: findings, calculation records, and ranking."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import pandas as pd

Severity = Literal["red", "amber", "info"]
ImpactType = Literal["recoverable", "sunk", "opportunity", "none"]
Effort = Literal["low", "medium", "high"]

EFFORT_ORDER = {"low": 0, "medium": 1, "high": 2}
IMPACT_LABEL = {
    "recoverable": "Recoverable now",
    "sunk": "Already paid - consolidate",
    "opportunity": "Optimisation opportunity (estimate)",
    "none": "No direct $ estimate",
}

# Days per month used to scale observed time windows to a monthly figure.
DAYS_PER_MONTH = 365.25 / 12


@dataclass
class Finding:
    id: str
    module: str
    kind: str  # key into thresholds.effort
    severity: Severity
    title: str
    detail: str
    action: str
    monthly_impact_usd: float
    impact_type: ImpactType
    effort: Effort
    calc_ref: str
    counted_in_headline: bool = True
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass
class Calc:
    """One entry in the 'How each number was calculated' appendix."""

    id: str
    title: str
    formula: str
    result: str
    inputs: dict[str, Any] = field(default_factory=dict)
    config_keys: list[str] = field(default_factory=list)
    caveat: str = ""


@dataclass
class ModuleResult:
    module: str
    title: str
    question: str
    metrics: dict[str, Any] = field(default_factory=dict)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    calcs: list[Calc] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    charts: dict[str, Any] = field(default_factory=dict)  # name -> chart spec data
    skipped: str | None = None  # reason, if the module could not run


def rank_actions(findings: list[Finding], n: int = 3) -> list[Finding]:
    """Top actions: counted findings with a $ estimate, largest first; ties go to lower effort."""
    candidates = [f for f in findings if f.counted_in_headline and f.monthly_impact_usd > 0]
    candidates.sort(key=lambda f: (-round(f.monthly_impact_usd, 2), EFFORT_ORDER[f.effort], f.id))
    return candidates[:n]


def fmt_usd(x: float, decimals: int = 0) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.{decimals}f}"


def fmt_pct(x: float, decimals: int = 0) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    return f"{x * 100:.{decimals}f}%"


def slug(s: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in str(s).lower()).strip("-")

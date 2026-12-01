"""Configuration models (pydantic) and YAML loading.

Every threshold and assumption the toolkit uses lives in one of these models, so it
is validated on load and can be printed into the report appendix verbatim.
"""

from __future__ import annotations

import datetime as dt
from importlib import resources
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Effort = Literal["low", "medium", "high"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- seats


class SeatTiers(_Strict):
    """Lower bounds (inclusive) on active_days_30d. Inactive is 0 active days."""

    light_min: int = 1
    regular_min: int = 5
    power_min: int = 15

    @model_validator(mode="after")
    def _ordered(self) -> SeatTiers:
        if not (0 < self.light_min < self.regular_min < self.power_min <= 30):
            raise ValueError(
                "seat tiers must satisfy 0 < light_min < regular_min < power_min <= 30"
            )
        return self


class SeatConfig(_Strict):
    tiers: SeatTiers = SeatTiers()
    reclaim_tiers: list[Literal["inactive", "light"]] = ["inactive"]
    hotspot_min_seats: int = 10
    hotspot_inactive_share: float = Field(0.25, ge=0, le=1)


# --------------------------------------------------------------------------- gpu


class WorkloadThresholds(_Strict):
    red_below_pct: float = Field(ge=0, le=100)
    amber_below_pct: float = Field(ge=0, le=100)

    @model_validator(mode="after")
    def _ordered(self) -> WorkloadThresholds:
        if self.red_below_pct > self.amber_below_pct:
            raise ValueError("red_below_pct must be <= amber_below_pct")
        return self


def _default_workloads() -> dict[str, WorkloadThresholds]:
    return {
        "training": WorkloadThresholds(red_below_pct=30, amber_below_pct=60),
        "inference": WorkloadThresholds(red_below_pct=15, amber_below_pct=40),
        "dev": WorkloadThresholds(red_below_pct=10, amber_below_pct=30),
        "unassigned": WorkloadThresholds(red_below_pct=30, amber_below_pct=60),
    }


class OffHours(_Strict):
    timezone: str = "UTC"
    weekday_start_hour: int = Field(20, ge=0, le=23)
    weekday_end_hour: int = Field(7, ge=0, le=23)
    weekends: bool = True
    idle_share_flag: float = Field(0.8, ge=0, le=1)


class GpuConfig(_Strict):
    idle_util_pct: float = Field(5, ge=0, le=100)
    workloads: dict[str, WorkloadThresholds] = Field(default_factory=_default_workloads)
    busy_util_pct: float = Field(80, ge=0, le=100)
    inefficient_sm_pct: float = Field(40, ge=0, le=100)
    inefficient_share_flag: float = Field(0.5, ge=0, le=1)
    max_sample_gap_minutes: float = Field(60, gt=0)
    off_hours: OffHours = OffHours()


# --------------------------------------------------------------------------- outcomes


class OutcomesConfig(_Strict):
    success_outcomes: list[str] = ["resolved"]
    retry_replays_full_request: bool = True
    hotspot_ratio: float = Field(4.0, gt=1)


# --------------------------------------------------------------------------- rates


class RatesConfig(_Strict):
    acceptable_markup: float = Field(1.3, ge=1)
    review_markup: float = Field(2.0, ge=1)
    pricing_stale_days: int = Field(90, ge=1)


class Thresholds(_Strict):
    seats: SeatConfig = SeatConfig()
    gpu: GpuConfig = GpuConfig()
    outcomes: OutcomesConfig = OutcomesConfig()
    rates: RatesConfig = RatesConfig()
    effort: dict[str, Effort] = Field(
        default_factory=lambda: {
            "seat_reclaim": "low",
            "gpu_offhours_shutdown": "low",
            "gpu_ondemand_idle": "low",
            "gpu_reserved_consolidation": "high",
            "gpu_inefficient": "medium",
            "gpu_underutilized": "medium",
            "llm_caching": "low",
            "llm_trimming": "medium",
            "llm_routing": "medium",
            "llm_retries": "medium",
            "llm_hotspot": "medium",
            "rate_markup": "medium",
            "rate_unverifiable": "low",
        }
    )


# --------------------------------------------------------------------------- pricing


class ModelPrice(_Strict):
    input_per_1m: float = Field(ge=0)
    cached_input_per_1m: float = Field(ge=0)
    output_per_1m: float = Field(ge=0)
    source_url: str | None = None


class Pricing(_Strict):
    illustrative: bool = True
    as_of: dt.date
    currency: str = "USD"
    models: dict[str, ModelPrice]

    def age_days(self, today: dt.date | None = None) -> int:
        return ((today or dt.date.today()) - self.as_of).days


# --------------------------------------------------------------------------- what-if


class CachingWhatIf(_Strict):
    enabled: bool = True
    target_cached_share: float = Field(0.5, ge=0, le=1)


class RoutingWhatIf(_Strict):
    enabled: bool = True
    cheap_model: str
    max_input_tokens: int = Field(4000, ge=0)
    use_cases: list[str] = []
    resolution_rate_change_pts: float = -2.0


class TrimmingWhatIf(_Strict):
    enabled: bool = True
    input_reduction_pct: float = Field(15, ge=0, le=100)


class RetriesWhatIf(_Strict):
    enabled: bool = True
    reduction_pct: float = Field(50, ge=0, le=100)


class WhatIf(_Strict):
    caching: CachingWhatIf = CachingWhatIf()
    trimming: TrimmingWhatIf = TrimmingWhatIf()
    routing: RoutingWhatIf
    retries: RetriesWhatIf = RetriesWhatIf()


# --------------------------------------------------------------------------- business case


class BusinessCase(_Strict):
    name: str
    monthly_volume: float = Field(ge=0)
    baseline_handle_minutes: float = Field(ge=0)
    loaded_labor_cost_hourly: float = Field(ge=0)
    automation_rate: float = Field(ge=0, le=1)
    accuracy: float = Field(ge=0, le=1)
    cost_per_error: float = Field(ge=0)
    human_review_rate: float = Field(ge=0, le=1)
    review_minutes: float = Field(ge=0)
    review_catch_rate: float = Field(0.9, ge=0, le=1)
    build_cost: float = Field(ge=0)
    monthly_run_cost: float = Field(ge=0)
    annual_maintenance_pct: float = Field(ge=0, le=1)
    ramp_months: int = Field(ge=0)
    discount_rate_annual: float = Field(ge=0, lt=1)
    horizon_months: int = Field(36, ge=1, le=120)
    sensitivity: dict[str, tuple[float, float]] = {}
    sensitivity_default_pct: float = Field(0.2, gt=0, lt=1)

    @field_validator("sensitivity")
    @classmethod
    def _known(cls, v: dict[str, tuple[float, float]]) -> dict[str, tuple[float, float]]:
        unknown = set(v) - set(cls.model_fields)
        if unknown:
            raise ValueError(f"unknown sensitivity parameters: {sorted(unknown)}")
        return v


# --------------------------------------------------------------------------- hitl


class ConfidenceCsv(_Strict):
    source: Literal["csv"]
    path: str
    column: str = "confidence"


class ConfidenceBeta(_Strict):
    source: Literal["beta"]
    a: float = Field(gt=0)
    b: float = Field(gt=0)
    samples: int = Field(20000, ge=100)
    seed: int = 7


class Hitl(_Strict):
    name: str
    daily_volume: float = Field(ge=0)
    operating_days_per_month: float = Field(22, gt=0)
    confidence: ConfidenceCsv | ConfidenceBeta = Field(discriminator="source")
    calibration: Literal["identity"] | list[tuple[float, float]] = "identity"
    threshold_min: float = Field(0.5, ge=0, le=1)
    threshold_max: float = Field(0.99, ge=0, le=1)
    threshold_step: float = Field(0.01, gt=0)
    review_minutes_per_item: float = Field(ge=0)
    reviewer_loaded_cost_hourly: float = Field(ge=0)
    productive_hours_per_reviewer_day: float = Field(6.0, gt=0)
    review_catch_rate: float = Field(0.95, ge=0, le=1)
    cost_per_undetected_error: float = Field(ge=0)

    @field_validator("calibration")
    @classmethod
    def _points(cls, v):  # noqa: ANN001
        if v == "identity":
            return v
        if len(v) < 2:
            raise ValueError("calibration needs at least two (confidence, accuracy) points")
        for c, a in v:
            if not (0 <= c <= 1 and 0 <= a <= 1):
                raise ValueError("calibration points must lie in [0, 1]")
        return sorted(v)


# --------------------------------------------------------------------------- loading

DEFAULT_FILES = {
    "thresholds": "thresholds.yaml",
    "pricing": "pricing.yaml",
    "whatif": "whatif.yaml",
    "business_case": "business_case.yaml",
    "hitl": "hitl.yaml",
}


def _read_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top level must be a mapping")
    return data


def default_path(kind: str) -> Path:
    return Path(str(resources.files("ai_roi_toolkit") / "defaults" / DEFAULT_FILES[kind]))


def resolve(kind: str, config_dir: Path | None = None, explicit: Path | None = None) -> Path:
    """Explicit path > file in config_dir > packaged default."""
    if explicit is not None:
        return explicit
    if config_dir is not None and (config_dir / DEFAULT_FILES[kind]).exists():
        return config_dir / DEFAULT_FILES[kind]
    return default_path(kind)


def load_thresholds(path: Path | None = None) -> Thresholds:
    return Thresholds.model_validate(_read_yaml(path or default_path("thresholds")))


def load_pricing(path: Path | None = None) -> Pricing:
    return Pricing.model_validate(_read_yaml(path or default_path("pricing")))


def load_whatif(path: Path | None = None) -> WhatIf:
    return WhatIf.model_validate(_read_yaml(path or default_path("whatif")))


def load_business_case(path: Path | None = None) -> BusinessCase:
    return BusinessCase.model_validate(_read_yaml(path or default_path("business_case")))


def load_hitl(path: Path | None = None) -> Hitl:
    return Hitl.model_validate(_read_yaml(path or default_path("hitl")))

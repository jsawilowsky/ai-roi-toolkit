"""summary.json: the machine-readable result, designed for downstream tools such as a
governance board pack. The pydantic models below are the source of truth for
docs/summary.schema.json (regenerate with `roi schema`)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"


class InputFile(BaseModel):
    name: str = Field(description="Logical input name, e.g. seats, gpu_metrics")
    path: str
    sha256: str
    rows_in: int
    rows_used: int


class Headline(BaseModel):
    recoverable_monthly_usd: float = Field(
        description="Spend that stops if the actions are taken: idle seats, idle on-demand GPUs"
    )
    sunk_idle_monthly_usd: float = Field(
        description="Idle reserved/committed capacity: already paid; consolidate onto it"
    )
    optimization_opportunity_monthly_usd: float = Field(
        description="Estimated savings under stated assumptions: LLM levers, vendor markups"
    )
    total_identified_monthly_usd: float = Field(description="Sum of the three figures above")
    recoverable_annual_usd: float


class FindingOut(BaseModel):
    id: str = Field(description="Stable identifier, e.g. seats-reclaim-m365-copilot")
    module: Literal["seats", "gpu", "outcomes", "rates"]
    kind: str = Field(description="Finding type; key into the effort table")
    severity: Literal["red", "amber", "info"]
    title: str
    detail: str
    action: str
    monthly_impact_usd: float
    impact_type: Literal["recoverable", "sunk", "opportunity", "none"]
    effort: Literal["low", "medium", "high"]
    counted_in_headline: bool = Field(
        description="False when the $ is already inside another finding (no double counting)"
    )
    calc_ref: str = Field(description="Anchor of the appendix entry explaining the number")
    evidence: dict[str, Any] = {}


class ModuleOut(BaseModel):
    status: Literal["ran", "skipped", "not_run"]
    title: str
    question: str
    skipped_reason: str | None = None
    metrics: dict[str, Any] = {}
    notes: list[str] = []


class Summary(BaseModel):
    schema_version: str = SCHEMA_VERSION
    tool: dict[str, str]
    generated_at: str = Field(description="ISO 8601 timestamp, UTC")
    organization: str
    currency: str = "USD"
    inputs: list[InputFile] = []
    headline: Headline
    top_actions: list[str] = Field(description="Finding ids, ranked by monthly $ impact")
    findings: list[FindingOut]
    modules: dict[str, ModuleOut]
    caveats: list[str]


def json_schema() -> dict:
    return Summary.model_json_schema()

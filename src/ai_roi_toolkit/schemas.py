"""Canonical input schemas and CSV validation.

Each input is described by a list of columns with a type and whether it may be blank.
`validate_frame` coerces a DataFrame to those types, drops rows that cannot be used,
and returns plain-English data-quality notes that the report prints.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import pandas as pd

ColType = Literal["str", "int", "float", "bool", "date", "datetime", "category"]


@dataclass(frozen=True)
class Column:
    name: str
    type: ColType
    required: bool = True  # column must be present
    nullable: bool = False  # values may be blank
    allowed: tuple[str, ...] | None = None
    min: float | None = None
    max: float | None = None
    description: str = ""


@dataclass(frozen=True)
class Schema:
    name: str
    columns: tuple[Column, ...]

    @property
    def names(self) -> list[str]:
        return [c.name for c in self.columns]


class SchemaError(ValueError):
    """Raised when an input cannot be used at all (e.g. a required column is missing)."""


@dataclass
class Validated:
    df: pd.DataFrame
    notes: list[str] = field(default_factory=list)
    rows_in: int = 0


SEATS = Schema(
    "seats",
    (
        Column(
            "user_id", "str", nullable=True, description="Blank = purchased but unassigned seat"
        ),
        Column("department", "str", nullable=True),
        Column("product", "str"),
        Column("seat_cost_monthly", "float", min=0),
        Column("last_active_date", "date", nullable=True, description="Blank = never active"),
        Column("active_days_30d", "int", min=0, max=30),
        Column("prompts_30d", "int", min=0),
    ),
)

GPU = Schema(
    "gpu_metrics",
    (
        Column("timestamp", "datetime"),
        Column("gpu_id", "str"),
        Column("node", "str", nullable=True),
        Column("workload_type", "category", allowed=("training", "inference", "dev", "unassigned")),
        Column("allocated", "bool"),
        Column("gpu_util_pct", "float", min=0, max=100),
        Column("sm_active_pct", "float", required=False, nullable=True, min=0, max=100),
        Column("dram_active_pct", "float", required=False, nullable=True, min=0, max=100),
        Column("hourly_cost", "float", min=0),
        Column("pricing_model", "category", allowed=("on_demand", "reserved", "committed")),
    ),
)

LLM_REQUESTS = Schema(
    "llm_requests",
    (
        Column("request_id", "str"),
        Column("timestamp", "datetime", nullable=True),
        Column("use_case", "str"),
        Column("model", "str"),
        Column("input_tokens", "int", min=0),
        Column("output_tokens", "int", min=0),
        Column("cached_tokens", "int", required=False, nullable=True, min=0),
        Column("latency_ms", "float", required=False, nullable=True, min=0),
        Column("retries", "int", required=False, nullable=True, min=0),
        Column("outcome", "category", allowed=("resolved", "escalated", "failed", "abandoned")),
        Column("cost_usd", "float", required=False, nullable=True, min=0),
    ),
)

INVOICES = Schema(
    "invoices",
    (
        Column("invoice_id", "str"),
        Column("vendor", "str"),
        Column("channel", "category", allowed=("direct", "reseller", "wrapper", "marketplace")),
        Column("department", "str", required=False, nullable=True),
        Column("underlying_model", "str", required=False, nullable=True),
        Column("period", "str", description="Billing month, YYYY-MM"),
        Column("amount_usd", "float", min=0),
        Column("input_tokens", "float", required=False, nullable=True, min=0),
        Column("output_tokens", "float", required=False, nullable=True, min=0),
    ),
)

ALL_SCHEMAS = {s.name: s for s in (SEATS, GPU, LLM_REQUESTS, INVOICES)}

_TRUE = {"true", "1", "yes", "y", "t"}
_FALSE = {"false", "0", "no", "n", "f"}


def _to_bool(s: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(s):
        return s.astype("boolean")
    m = s.astype("string").str.strip().str.lower()
    out = pd.Series(pd.NA, index=s.index, dtype="boolean")
    out[m.isin(_TRUE)] = True
    out[m.isin(_FALSE)] = False
    return out


def validate_frame(df: pd.DataFrame, schema: Schema) -> Validated:
    """Coerce `df` to `schema`. Raises SchemaError for unusable input; otherwise drops
    unusable rows and records a note for each kind of problem."""
    rows_in = len(df)
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    missing = [c.name for c in schema.columns if c.required and c.name not in df.columns]
    if missing:
        raise SchemaError(f"{schema.name}: missing required column(s): {', '.join(missing)}")
    notes: list[str] = []
    bad = pd.Series(False, index=df.index)

    for col in schema.columns:
        if col.name not in df.columns:
            df[col.name] = pd.NA
        raw = df[col.name]
        blank = raw.isna() | (raw.astype("string").str.strip() == "")
        if col.type in ("int", "float"):
            val = pd.to_numeric(raw.where(~blank), errors="coerce")
        elif col.type == "bool":
            val = _to_bool(raw.where(~blank))
        elif col.type == "date":
            val = pd.to_datetime(raw.where(~blank), errors="coerce").dt.normalize()
        elif col.type == "datetime":
            val = pd.to_datetime(raw.where(~blank), errors="coerce", utc=True, format="mixed")
        else:
            val = raw.where(~blank).astype("string").str.strip()
        unparseable = val.isna() & ~blank
        if unparseable.any():
            notes.append(
                f"{schema.name}.{col.name}: {int(unparseable.sum())} value(s) could not be "
                f"parsed as {col.type}"
            )
        null = val.isna()
        if not col.nullable and null.any():
            notes.append(
                f"{schema.name}.{col.name}: {int(null.sum())} row(s) dropped (blank or invalid)"
            )
            bad |= null
        if col.allowed is not None:
            outside = val.notna() & ~val.isin(col.allowed)
            if outside.any():
                notes.append(
                    f"{schema.name}.{col.name}: {int(outside.sum())} row(s) dropped "
                    f"(value not in {', '.join(col.allowed)})"
                )
                bad |= outside
        if col.min is not None or col.max is not None:
            num = pd.to_numeric(val, errors="coerce")
            out_of_range = pd.Series(False, index=df.index)
            if col.min is not None:
                out_of_range |= num < col.min
            if col.max is not None:
                out_of_range |= num > col.max
            out_of_range = out_of_range.fillna(False)
            if out_of_range.any():
                notes.append(
                    f"{schema.name}.{col.name}: {int(out_of_range.sum())} row(s) dropped "
                    f"(outside {col.min}..{col.max})"
                )
                bad |= out_of_range
        if col.type == "int":
            val = val.round().astype("Int64")
        elif col.type == "float":
            val = val.astype("Float64").astype(float)
        df[col.name] = val

    df = df.loc[~bad, schema.names].reset_index(drop=True)
    return Validated(df=df, notes=notes, rows_in=rows_in)


def load_csv(path: Path, schema: Schema) -> Validated:
    if not Path(path).exists():
        raise SchemaError(f"{schema.name}: file not found: {path}")
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=True)
    except pd.errors.EmptyDataError:
        df = pd.DataFrame(columns=schema.names)
    return validate_frame(df, schema)


def schema_markdown(schema: Schema) -> str:
    lines = ["| column | type | required | blank allowed | notes |", "|---|---|---|---|---|"]
    for c in schema.columns:
        note = c.description
        if c.allowed:
            note = (note + " " if note else "") + "One of: " + ", ".join(c.allowed)
        lines.append(
            f"| `{c.name}` | {c.type} | {'yes' if c.required else 'no'} | "
            f"{'yes' if c.nullable else 'no'} | {note} |"
        )
    return "\n".join(lines)

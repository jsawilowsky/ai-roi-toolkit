"""Shared helpers for seat and GPU adapters."""

from __future__ import annotations

import datetime as dt

import pandas as pd

from ..schemas import GPU, SEATS, Schema


def apply_map(df: pd.DataFrame, column_map: dict[str, str]) -> pd.DataFrame:
    """Rename vendor columns to canonical names. Header matching ignores case and
    surrounding spaces. Missing source columns raise KeyError with a helpful message."""
    norm = {str(c).strip().lower(): c for c in df.columns}
    rename = {}
    for src, dst in column_map.items():
        key = src.strip().lower()
        if key not in norm:
            raise KeyError(
                f"export has no column '{src}' (needed for '{dst}'). Columns found: "
                f"{', '.join(map(str, df.columns))}. Update COLUMN_MAP for your export."
            )
        rename[norm[key]] = dst
    return df.rename(columns=rename)[list(rename.values())]


def active_days_from_last_activity(
    last_active: pd.Series, as_of: dt.date, assume_days_if_recent: int = 1
) -> pd.Series:
    """Fallback when an export has only a last-activity date, not daily activity.

    Users with no activity in the 30 days before `as_of` get 0 (inactive: reliable).
    Users active in that window get `assume_days_if_recent` (default 1 = "light"),
    because the export cannot say how often they were active. Tiers above "inactive"
    are therefore NOT meaningful with this fallback; seat reclaim figures still are.
    """
    last = pd.to_datetime(last_active, errors="coerce")
    cutoff = pd.Timestamp(as_of) - pd.Timedelta(days=30)
    recent = last.notna() & (last > cutoff)
    return recent.astype(int) * assume_days_if_recent


def active_days_from_daily(
    daily: pd.DataFrame, user_col: str, date_col: str, as_of: dt.date
) -> pd.Series:
    """Count distinct active days per user in the 30 days up to `as_of`."""
    d = pd.to_datetime(daily[date_col], errors="coerce").dt.normalize()
    start = pd.Timestamp(as_of) - pd.Timedelta(days=29)
    m = d.between(start, pd.Timestamp(as_of))
    return daily.loc[m].assign(_d=d[m]).groupby(user_col)["_d"].nunique()


def join_department(
    seats: pd.DataFrame, directory: pd.DataFrame | None, key: str = "user_id"
) -> pd.DataFrame:
    """Attach department from an HR/Entra ID/Okta export with columns [user_id, department]."""
    if directory is None:
        if "department" not in seats:
            seats = seats.assign(department="Unknown")
        return seats
    d = directory[[key, "department"]].drop_duplicates(key)
    return seats.drop(columns=["department"], errors="ignore").merge(d, on=key, how="left")


def finalize(df: pd.DataFrame, schema: Schema) -> pd.DataFrame:
    """Order columns as the schema expects, adding blank optional columns."""
    for c in schema.names:
        if c not in df.columns:
            df[c] = pd.NA
    return df[schema.names]


def finalize_seats(df: pd.DataFrame) -> pd.DataFrame:
    return finalize(df, SEATS)


def finalize_gpu(df: pd.DataFrame) -> pd.DataFrame:
    return finalize(df, GPU)

"""ChatGPT Enterprise / Team -> seats.csv

Source: the workspace's user analytics export (workspace settings > analytics,
or the Compliance / admin APIs), which reports per-user activity. Depending on the
export you receive either one row per user (with a last-active date and message
count) or one row per user per day. Use `daily` mode for the second form: it gives
real active-day counts and therefore meaningful light/regular/power tiers.

Verify column names against an export from your workspace before use.
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

from .base import (
    active_days_from_daily,
    active_days_from_last_activity,
    apply_map,
    finalize_seats,
    join_department,
)

PRODUCT = "ChatGPT Enterprise"
COLUMN_MAP = {
    "email": "user_id",
    "last_day_active": "last_active_date",
    "messages": "prompts_30d",
}
DAILY_COLUMN_MAP = {"email": "user_id", "date": "date", "messages": "prompts"}


def to_canonical(
    export: pd.DataFrame,
    *,
    seat_cost_monthly: float,
    as_of: dt.date,
    directory: pd.DataFrame | None = None,
    daily: bool = False,
    column_map: dict[str, str] | None = None,
) -> pd.DataFrame:
    if daily:
        d = apply_map(export, column_map or DAILY_COLUMN_MAP)
        days = active_days_from_daily(d, "user_id", "date", as_of)
        dates = pd.to_datetime(d["date"], errors="coerce")
        in_window = dates.between(pd.Timestamp(as_of) - pd.Timedelta(days=29), pd.Timestamp(as_of))
        prompts = pd.to_numeric(d["prompts"], errors="coerce").fillna(0).where(in_window, 0)
        g = d.assign(date=dates, prompts=prompts).groupby("user_id")
        df = pd.DataFrame(
            {
                "last_active_date": g["date"].max().dt.date,
                "prompts_30d": g["prompts"].sum().astype(int),
            }
        )
        df["active_days_30d"] = days.reindex(df.index).fillna(0).astype(int)
        df = df.reset_index()
    else:
        df = apply_map(export, column_map or COLUMN_MAP)
        df["last_active_date"] = pd.to_datetime(df["last_active_date"], errors="coerce").dt.date
        df["active_days_30d"] = active_days_from_last_activity(df["last_active_date"], as_of)
    df["product"] = PRODUCT
    df["seat_cost_monthly"] = seat_cost_monthly
    return finalize_seats(join_department(df, directory))

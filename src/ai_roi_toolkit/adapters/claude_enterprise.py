"""Claude Team / Enterprise -> seats.csv

Source: the organisation's member list and usage analytics available to admins
(admin settings: members and analytics exports). Export the member list (email,
role, seat type) and per-user activity; if activity is available per day, use
`daily=True` for meaningful tiers, otherwise the last-activity fallback applies.

Verify column names against an export from your organisation before use.
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

from . import chatgpt_enterprise
from .base import finalize_seats

PRODUCT = "Claude Enterprise"
COLUMN_MAP = {
    "email": "user_id",
    "last_active": "last_active_date",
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
    # Same shape of logic as ChatGPT Enterprise; only the column names differ.
    df = chatgpt_enterprise.to_canonical(
        export,
        seat_cost_monthly=seat_cost_monthly,
        as_of=as_of,
        directory=directory,
        daily=daily,
        column_map=column_map or (DAILY_COLUMN_MAP if daily else COLUMN_MAP),
    )
    df["product"] = PRODUCT
    return finalize_seats(df)

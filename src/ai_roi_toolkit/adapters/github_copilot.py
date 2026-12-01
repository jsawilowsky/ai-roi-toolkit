"""GitHub Copilot (Business / Enterprise) -> seats.csv

Source: the seat assignments API, GET /orgs/{org}/copilot/billing/seats (or the
enterprise equivalent), flattened to CSV, e.g. with
    gh api --paginate /orgs/ORG/copilot/billing/seats \
      --jq '.seats[] | [.assignee.login, .last_activity_at, .created_at] | @csv'
Fields used: assignee.login, last_activity_at. The API reports last activity only,
so active_days_30d uses the last-activity fallback (inactive vs active is reliable;
light/regular/power is not). For daily activity, use the Copilot usage metrics
exports and `active_days_from_daily`.

Verify field names against your API version before use.
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

from .base import active_days_from_last_activity, apply_map, finalize_seats, join_department

PRODUCT = "GitHub Copilot"
COLUMN_MAP = {
    "assignee.login": "user_id",
    "last_activity_at": "last_active_date",
}


def to_canonical(
    export: pd.DataFrame,
    *,
    seat_cost_monthly: float,
    as_of: dt.date,
    directory: pd.DataFrame | None = None,
    column_map: dict[str, str] | None = None,
) -> pd.DataFrame:
    df = apply_map(export, column_map or COLUMN_MAP)
    df["last_active_date"] = pd.to_datetime(
        df["last_active_date"], errors="coerce", utc=True
    ).dt.date
    df["active_days_30d"] = active_days_from_last_activity(df["last_active_date"], as_of)
    df["prompts_30d"] = 0  # not reported by the seats API
    df["product"] = PRODUCT
    df["seat_cost_monthly"] = seat_cost_monthly
    return finalize_seats(join_department(df, directory))

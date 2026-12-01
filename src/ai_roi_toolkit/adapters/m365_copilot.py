"""Microsoft 365 Copilot -> seats.csv

Source: Microsoft 365 admin center > Reports > Usage > Microsoft 365 Copilot >
export (per-user table), or the equivalent Microsoft Graph usage report. The export
typically has a user principal name and a last-activity date per user (plus
per-app last-activity columns). It does not include department: join an Entra ID
user export (user principal name -> department) via `directory`.

Licensed users who never used Copilot appear with a blank last-activity date; they
count as inactive. Unassigned licences do not appear in the usage report: add them
from the licence count in the admin center as rows with a blank user_id.

Note: tenants with report obfuscation enabled show hashed user names; either disable
it for the export or obfuscate the directory export the same way.

Verify column names against an export from your tenant before use.
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

from .base import active_days_from_last_activity, apply_map, finalize_seats, join_department

PRODUCT = "M365 Copilot"
COLUMN_MAP = {
    "User Principal Name": "user_id",
    "Last Activity Date": "last_active_date",
}


def to_canonical(
    export: pd.DataFrame,
    *,
    seat_cost_monthly: float,
    as_of: dt.date,
    directory: pd.DataFrame | None = None,
    unassigned_seats: int = 0,
    column_map: dict[str, str] | None = None,
) -> pd.DataFrame:
    df = apply_map(export, column_map or COLUMN_MAP)
    df["last_active_date"] = pd.to_datetime(df["last_active_date"], errors="coerce").dt.date
    df["active_days_30d"] = active_days_from_last_activity(df["last_active_date"], as_of)
    df["prompts_30d"] = 0
    df = join_department(df, directory)
    if unassigned_seats:
        spare = pd.DataFrame(
            {
                "user_id": [""] * unassigned_seats,
                "department": "",
                "active_days_30d": 0,
                "prompts_30d": 0,
            }
        )
        df = pd.concat([df, spare], ignore_index=True)
    df["product"] = PRODUCT
    df["seat_cost_monthly"] = seat_cost_monthly
    return finalize_seats(df)

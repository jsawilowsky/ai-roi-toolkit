# Adapters: getting your data in

The toolkit reads four canonical CSVs ([input-formats.md](input-formats.md)). The
modules in `src/ai_roi_toolkit/adapters/` are **documented starting points** for common
sources. Each one has a `COLUMN_MAP` at the top and a `to_canonical(...)` function.

> Vendors rename export columns without notice. Before relying on an adapter, open a
> real export from your tenant, compare its headers with `COLUMN_MAP`, and edit the map
> (or pass `column_map=` to `to_canonical`). A missing column raises an error that
> lists the columns actually found.

```python
import datetime as dt
import pandas as pd
from ai_roi_toolkit.adapters import m365_copilot

export = pd.read_csv("copilot_usage_export.csv")
directory = pd.read_csv("entra_users.csv")  # columns: user_id, department
seats = m365_copilot.to_canonical(
    export,
    seat_cost_monthly=30.0,
    as_of=dt.date(2026, 10, 31),
    directory=directory,
    unassigned_seats=40,
)
seats.to_csv("data/seats.csv", index=False)
```

## Seat sources -> `seats.csv`

| Source | Where to export | What it provides | Gaps the adapter fills |
|---|---|---|---|
| **Microsoft 365 Copilot** (`m365_copilot`) | M365 admin center > Reports > Usage > Microsoft 365 Copilot (per-user export), or the Graph usage reports | User principal name, last activity date (overall and per app) | No department: join an Entra ID export. Unassigned licences are not listed: pass `unassigned_seats`. |
| **ChatGPT Enterprise / Team** (`chatgpt_enterprise`) | Workspace admin analytics export (per user, or per user per day) | Email, activity dates, message counts | Use `daily=True` with per-day exports for real active-day counts. |
| **Claude Team / Enterprise** (`claude_enterprise`) | Admin settings: member list and usage analytics exports | Email, activity, message counts | Same logic as ChatGPT Enterprise; only column names differ. |
| **GitHub Copilot** (`github_copilot`) | `GET /orgs/{org}/copilot/billing/seats` (flattened with `gh api --jq`) | Login, `last_activity_at` | No department: join your directory on login. |

**Last-activity-only exports.** Several sources report only the last activity date.
The adapter then sets `active_days_30d` to 0 (no activity in the last 30 days) or 1
(some activity). Inactive vs active, and therefore idle cost and seats to reclaim, are
reliable. Light / regular / power tiers are not. Use a per-day export when available.

**Seat cost.** Use your contract price per seat per month, not list price.

## GPU sources -> `gpu_metrics.csv`

Utilisation telemetry never contains cost or purpose. Every GPU adapter therefore takes
an **inventory** frame with one row per GPU:

| column | example | source |
|---|---|---|
| `gpu_id` | `node-a-3` | must match the id built from telemetry (`<host>-<gpu index>`) |
| `node` | `node-a` | |
| `workload_type` | `training` / `inference` / `dev` / `unassigned` | cluster labels, namespace, or a spreadsheet |
| `hourly_cost` | `2.60` | billing export: effective hourly cost per GPU |
| `pricing_model` | `on_demand` / `reserved` / `committed` | billing export (on-demand vs reservation, savings plan or CUD) |

| Source | Module | Metric mapping |
|---|---|---|
| **DCGM exporter** (Prometheus) | `dcgm` | `DCGM_FI_DEV_GPU_UTIL` (0-100) -> `gpu_util_pct`; `DCGM_FI_PROF_SM_ACTIVE` (0-1, x100) -> `sm_active_pct`; `DCGM_FI_PROF_DRAM_ACTIVE` (0-1, x100) -> `dram_active_pct`. Export a range query in long format: `timestamp, metric, Hostname, gpu, value`. |
| **nvidia-smi logs** | `nvidia_smi` | `nvidia-smi --query-gpu=timestamp,index,uuid,utilization.gpu,utilization.memory --format=csv,nounits -l 60`. `utilization.gpu` -> `gpu_util_pct`; `utilization.memory` -> `dram_active_pct` (approximation). No SM activity, so the "busy but inefficient" check is skipped. |
| **AWS CloudWatch** | `cloud_monitoring` (`provider="aws"`) | CloudWatch agent NVIDIA metrics `nvidia_smi_utilization_gpu`, `nvidia_smi_utilization_memory`. |
| **GCP Cloud Monitoring** | `cloud_monitoring` (`provider="gcp"`) | Ops Agent `agent.googleapis.com/gpu/utilization`. On GKE with DCGM metrics, use the `dcgm` adapter. |
| **Azure Monitor** | use `dcgm` | Azure does not publish VM GPU utilisation by default. AKS clusters typically scrape dcgm-exporter into Azure Managed Prometheus; export that and use `dcgm`. |

**Allocation.** `allocated` should say whether a job or pod held the GPU at that time
(from the scheduler or kube-state-metrics). The DCGM adapter accepts an optional
`allocation` frame; otherwise every sample is treated as allocated, so idle time shows
up as "allocated but idle".

## Request logs -> `llm_requests.csv`

Most teams already log requests in an API gateway or observability tool. Export one row
per request with the columns in [input-formats.md](input-formats.md). Map `outcome`
from your application's own signal: a ticket closed without a human, a user
thumbs-up, a draft accepted. If no outcome signal exists, that is the first finding:
you cannot measure cost per outcome without one.

## Invoices -> `invoices.csv`

One row per vendor, model and billing month, taken from invoices or the vendor's usage
portal. When a vendor will not disclose the model or token counts, leave them blank; the
report lists that spend as "cannot be checked".

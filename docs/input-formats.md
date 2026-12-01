# Input formats

All inputs are CSV files with a header row. Column names are case-sensitive and must
match exactly; extra columns are ignored. Rows that cannot be used (a blank required
value, a value outside the allowed range or list) are dropped, and the report lists
how many were dropped and why under "Data quality notes".

To produce these files from vendor exports, see [adapters.md](adapters.md).

### `seats.csv`

| column | type | required | blank allowed | notes |
|---|---|---|---|---|
| `user_id` | str | yes | yes | Blank = purchased but unassigned seat |
| `department` | str | yes | yes |  |
| `product` | str | yes | no |  |
| `seat_cost_monthly` | float | yes | no |  |
| `last_active_date` | date | yes | yes | Blank = never active |
| `active_days_30d` | int | yes | no |  |
| `prompts_30d` | int | yes | no |  |

### `gpu_metrics.csv`

| column | type | required | blank allowed | notes |
|---|---|---|---|---|
| `timestamp` | datetime | yes | no |  |
| `gpu_id` | str | yes | no |  |
| `node` | str | yes | yes |  |
| `workload_type` | category | yes | no | One of: training, inference, dev, unassigned |
| `allocated` | bool | yes | no |  |
| `gpu_util_pct` | float | yes | no |  |
| `sm_active_pct` | float | no | yes |  |
| `dram_active_pct` | float | no | yes |  |
| `hourly_cost` | float | yes | no |  |
| `pricing_model` | category | yes | no | One of: on_demand, reserved, committed |

### `llm_requests.csv`

| column | type | required | blank allowed | notes |
|---|---|---|---|---|
| `request_id` | str | yes | no |  |
| `timestamp` | datetime | yes | yes |  |
| `use_case` | str | yes | no |  |
| `model` | str | yes | no |  |
| `input_tokens` | int | yes | no |  |
| `output_tokens` | int | yes | no |  |
| `cached_tokens` | int | no | yes |  |
| `latency_ms` | float | no | yes |  |
| `retries` | int | no | yes |  |
| `outcome` | category | yes | no | One of: resolved, escalated, failed, abandoned |
| `cost_usd` | float | no | yes |  |

### `invoices.csv`

| column | type | required | blank allowed | notes |
|---|---|---|---|---|
| `invoice_id` | str | yes | no |  |
| `vendor` | str | yes | no |  |
| `channel` | category | yes | no | One of: direct, reseller, wrapper, marketplace |
| `department` | str | no | yes |  |
| `underlying_model` | str | no | yes |  |
| `period` | str | yes | no | Billing month, YYYY-MM |
| `amount_usd` | float | yes | no |  |
| `input_tokens` | float | no | yes |  |
| `output_tokens` | float | no | yes |  |

## Notes

- **Timestamps** are ISO 8601. Values without a timezone are read as UTC. Off-hours are
  evaluated in `gpu.off_hours.timezone` from `thresholds.yaml`.
- **Booleans** (`allocated`) accept true/false, 1/0, yes/no.
- **`gpu_metrics.csv`** holds one row per GPU per sample. Any regular sampling interval
  works (1 to 15 minutes is typical). Each row represents time you pay for at
  `hourly_cost`.
- **`llm_requests.csv`**: `cached_tokens` is the part of `input_tokens` served from a
  prompt cache. `retries` counts extra attempts made for the same request. If you
  have the billed cost per request, put it in `cost_usd`; otherwise the cost is
  computed from token counts and `pricing.yaml`.
- **`invoices.csv`**: one row per vendor, per model, per billing month. `period` is
  `YYYY-MM`. Leave `underlying_model` or the token columns blank when the vendor does
  not disclose them; that spend is reported as "cannot be checked".

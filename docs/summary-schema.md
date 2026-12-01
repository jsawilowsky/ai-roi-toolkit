# `summary.json` schema (version 1.0)

Every run writes `summary.json` next to the HTML and Markdown reports. It holds the
headline numbers and every finding in a stable, machine-readable form, so that other
tools (for example a governance board-pack generator) can use the results without
parsing the report.

- Formal JSON Schema: [`summary.schema.json`](summary.schema.json), generated from the
  pydantic models in `src/ai_roi_toolkit/report/summary.py` (`roi schema` regenerates
  it; a test fails if the two drift apart).
- All money is in `currency` (USD by default) **per month** unless the field name says
  `annual`.
- `NaN` and infinite values are written as `null`.

## Versioning

`schema_version` follows semantic versioning:

- **Minor** (1.0 -> 1.1): new optional fields or new `kind` values. Consumers should
  ignore fields they do not know.
- **Major** (1.x -> 2.0): a field is removed, renamed or changes meaning.

## Top level

| field | type | description |
|---|---|---|
| `schema_version` | string | `"1.0"` |
| `tool` | object | `{name, version}` of the toolkit that produced the file |
| `generated_at` | string | ISO 8601 UTC timestamp |
| `organization` | string | Name passed with `--org` |
| `currency` | string | ISO 4217 code |
| `inputs` | array of [InputFile](#inputfile) | Files read, with hashes for audit trails |
| `headline` | [Headline](#headline) | The three money buckets |
| `top_actions` | array of string | Finding `id`s, ranked by monthly impact (max 3) |
| `findings` | array of [Finding](#finding) | Every finding, from all audit modules |
| `modules` | object of [Module](#module) | Keyed by `seats`, `gpu`, `outcomes`, `rates`, `business_case`, `hitl` (only modules that ran) |
| `caveats` | array of string | Plain-English limits of the analysis; show them with the numbers |

## Headline

| field | description |
|---|---|
| `recoverable_monthly_usd` | Spend that stops if the actions are taken: unused seats, idle on-demand GPU-hours |
| `sunk_idle_monthly_usd` | Idle reserved/committed GPU capacity. Already paid: not a cash saving |
| `optimization_opportunity_monthly_usd` | Estimates under stated assumptions: LLM levers, vendor markups above the acceptable level |
| `total_identified_monthly_usd` | Sum of the three above |
| `recoverable_annual_usd` | `recoverable_monthly_usd x 12` |

Board packs should present `recoverable_monthly_usd` as the firm figure and label the
other two as described. Do not present the total as savings.

## Finding

| field | type | description |
|---|---|---|
| `id` | string | Stable identifier, e.g. `seats-reclaim-m365-copilot`, `gpu-offhours-ondemand`. Stable across runs on the same data, so it can be tracked over time |
| `module` | `seats` \| `gpu` \| `outcomes` \| `rates` | Source module |
| `kind` | string | Finding type, e.g. `seat_reclaim`, `gpu_offhours_shutdown`, `llm_retries`, `rate_markup`, `rate_unverifiable` |
| `severity` | `red` \| `amber` \| `info` | |
| `title` | string | One-line headline, suitable for a slide |
| `detail` | string | One or two sentences of evidence |
| `action` | string | Recommended action |
| `monthly_impact_usd` | number | Monthly dollar impact; `0` when there is no estimate |
| `impact_type` | `recoverable` \| `sunk` \| `opportunity` \| `none` | Which headline bucket it belongs to |
| `effort` | `low` \| `medium` \| `high` | Effort to act (configurable per `kind`) |
| `counted_in_headline` | boolean | `false` when the dollars are already inside another finding (a department hot spot inside a product-level finding, for example). Sum only findings where this is `true` |
| `calc_ref` | string | Anchor of the appendix entry in `report.html` that explains the number (`report.html#<calc_ref>`) |
| `evidence` | object | Module-specific supporting values (GPU ids, product, markup, ...) |

## Module

| field | type | description |
|---|---|---|
| `status` | `ran` \| `skipped` | `skipped` when the input was empty or unusable |
| `title`, `question` | string | Module name and the question it answers |
| `skipped_reason` | string or null | Why the module was skipped |
| `metrics` | object | Module-specific headline metrics (see below) |
| `notes` | array of string | Data-quality notes (rows dropped, gaps, stale prices) |

Key metrics per module (all monthly unless noted):

- **seats**: `paid_seats`, `active_seats`, `inactive_seats`, `unassigned_seats`,
  `seats_to_reclaim`, `monthly_seat_spend`, `idle_cost_monthly`, `active_share`,
  `tier_counts`
- **gpu**: `gpus`, `window_days`, `spend_monthly`, `mean_util_allocated`,
  `ondemand_idle_monthly`, `committed_idle_monthly`, `idle_capacity_cost_monthly`
  (upper bound), `inefficient_gpus`, `offhours_idle_gpus`, `status_counts`,
  `sm_available`
- **outcomes**: `requests`, `total_cost_monthly`, `cost_per_success_overall`,
  `whatif_savings_monthly`, `pricing_illustrative`
- **rates**: `spend_monthly`, `verifiable_spend_monthly`, `unverifiable_monthly`,
  `excess_monthly`, `acceptable_markup`, `pricing_as_of`, `pricing_stale`
- **business_case**: `name`, `npv`, `payback_month` (null if not within horizon),
  `horizon_months`, `steady_state_monthly_net`, `most_sensitive`, `inputs`
- **hitl**: `name`, `recommended_threshold`, `review_share`, `reviewers_needed`,
  `reviewer_fte`, `total_cost_monthly`, `review_cost_monthly`, `error_cost_monthly`

## InputFile

| field | description |
|---|---|
| `name` | Input type: `seats`, `gpu_metrics`, `llm_requests`, `invoices` |
| `path` | Path as given on the command line |
| `sha256` | Hash of the file, so a board pack can show exactly which data was used |
| `rows_in`, `rows_used` | Rows read, and rows left after validation |

## Example (abridged)

```json
{
  "schema_version": "1.0",
  "tool": {"name": "ai-roi-toolkit", "version": "0.1.0"},
  "generated_at": "2026-12-01T23:24:19Z",
  "organization": "Exemplar Widgets Inc. (fictional)",
  "currency": "USD",
  "headline": {
    "recoverable_monthly_usd": 29406.57,
    "sunk_idle_monthly_usd": 6602.19,
    "optimization_opportunity_monthly_usd": 6064.37,
    "total_identified_monthly_usd": 42073.13,
    "recoverable_annual_usd": 352878.84
  },
  "top_actions": ["gpu-offhours-ondemand", "seats-reclaim-m365-copilot", "gpu-committed-idle"],
  "findings": [
    {
      "id": "seats-reclaim-m365-copilot",
      "module": "seats",
      "kind": "seat_reclaim",
      "severity": "amber",
      "title": "Reclaim 239 unused M365 Copilot seats",
      "detail": "239 of 1,180 seats (20%) had no activity in 30 days. ...",
      "action": "Remove or reassign these seats before the next renewal; ...",
      "monthly_impact_usd": 7170.0,
      "impact_type": "recoverable",
      "effort": "low",
      "counted_in_headline": true,
      "calc_ref": "seats-idle-cost",
      "evidence": {"product": "M365 Copilot", "paid_seats": 1180, "seats_to_reclaim": 239}
    }
  ],
  "modules": {"seats": {"status": "ran", "metrics": {"paid_seats": 2087}}},
  "caveats": ["Activity is not value. ..."]
}
```

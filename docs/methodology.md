# Methodology and caveats

This document explains every calculation in plain terms. The HTML report carries the
same material, with the actual inputs and results, in its appendix "How each number was
calculated". Every threshold mentioned here is configurable in `thresholds.yaml`,
`whatif.yaml`, `pricing.yaml`, `business_case.yaml` or `hitl.yaml` (run `roi init` to
get editable copies).

## Headline: three buckets, not one number

The executive summary deliberately separates three kinds of money:

| Bucket | Contains | Why it is separate |
|---|---|---|
| **Recoverable now** | Unused seats; idle hours on on-demand GPUs | Spend stops if you act. This is the only firm saving. |
| **Already paid, sitting idle** | Idle hours on reserved or committed GPUs | Switching these off saves nothing. The value is in moving work onto them instead of buying more. |
| **Optimisation opportunity** | LLM what-if levers; vendor markups above an acceptable level | Estimates that depend on stated assumptions. |

A finding whose dollars are already inside another finding (for example "Legal has 38%
idle Copilot seats", which is part of "Reclaim unused Copilot seats") is shown but marked
`counted_in_headline: false`, so nothing is counted twice.

**Top actions** are the three counted findings with the largest monthly impact. Ties
go to the lower-effort action. Effort labels are a judgment per finding type and can
be edited in `thresholds.yaml` under `effort`.

**Monthly scaling.** Time-series inputs (GPU metrics, request logs) are scaled to a
month as `observed value x 30.44 / days observed`. Invoices are averaged over the
number of distinct billing months.

## 1. Seat utilisation

- Tier per seat from `active_days_30d`: inactive (0), light (1-4), regular (5-14),
  power (15+).
- Seats with a blank `user_id` (bought, never assigned) are inactive regardless of
  other columns.
- Idle cost = sum of `seat_cost_monthly` for seats in `reclaim_tiers` (default:
  inactive only).
- Hot spots: product x department groups with at least 10 seats and at least 25%
  inactive.

**Cannot tell you:** whether active users get value. Daily use of a tool can still be
low-value work. Savings also arrive only at renewal or true-down dates.

## 2. GPU utilisation

- **Hours.** Each sample counts for the time until that GPU's next sample. Gaps longer
  than `max_sample_gap_minutes` fall back to the GPU's median interval, so a collector
  outage is not counted as idle or busy time.
- **Idle GPU-hour cost (headline):** `hourly_cost x hours` for samples with
  `gpu_util_pct < 5`, split by `pricing_model`. On-demand counts as recoverable;
  reserved/committed counts as already paid.
- **Unused-capacity cost (upper bound):** `hourly_cost x hours x (1 - util/100)`. This
  is reported, but not used in the headline, because `gpu_util_pct` measures time busy,
  not work done. A GPU at 70% still has to be on.
- **Underutilised:** time-weighted mean util while allocated, compared with
  per-workload bands. Defaults:

  | Workload | Red | Amber |
  |---|---|---|
  | training | < 30% | < 60% |
  | inference | < 15% | < 40% |
  | dev | < 10% | < 30% |

  Inference has a lower bar because serving capacity needs headroom to absorb traffic
  peaks without breaching latency targets.
- **Busy but inefficient:** at least half of allocated hours have `gpu_util > 80` and
  `sm_active < 40`. The nvidia-smi "utilization" figure (DCGM `DCGM_FI_DEV_GPU_UTIL`) is
  the share of time at least one kernel is running. A single small kernel keeps it at
  100% while most streaming multiprocessors idle. `DCGM_FI_PROF_SM_ACTIVE` measures how
  much of the chip is working. This check is skipped when SM activity is not supplied.
- **Off-hours idle:** off-hours default to weekdays 20:00-07:00 plus weekends, in a
  configurable timezone. A GPU is flagged when at least 80% of its weekend hours, its
  weeknight hours or all its off-hours are idle, *and* it is busy in the weekday daytime.
  GPUs idle around the clock are reported separately ("idle 24/7"), because the fix is
  different.

**Cannot tell you:** whether a job is *worth* running, whether memory (not compute) is
the binding constraint, or whether idle inference capacity is deliberate headroom for a
latency SLO.

## 3. Cost per outcome

- Request cost = `cost_usd` if present, otherwise
  `[(input - cached) x input_price + cached x cached_price + output x output_price] / 1e6`,
  multiplied by `(1 + retries)` (each retry is assumed to replay the full request).
- **Cost per successful outcome** = cost of *all* requests in the slice (including
  failed, escalated and abandoned) / number of successful requests. Success defaults to
  `resolved`.
- **What-if levers** are applied in a fixed order: caching, trimming, routing,
  retries. Each saving is the cost before that lever minus the cost after it, so the
  savings add up exactly. Routing uses a simple, explainable rule: `use_case in
  [list] and input_tokens < N`. The assumed change in resolution rate is printed next
  to the result.
- Hot spot: a use case whose cost per success is at least 4x the median of the other
  use cases.

**Cannot tell you:** the value of an outcome, the human cost of escalations, or
whether a cheaper model would actually resolve the routed requests. A/B test before
switching. Token prices shipped with the toolkit are illustrative placeholders.

## 3b. Effective rate check

- For each vendor and model: `markup = invoiced amount / list cost`, where list cost
  uses the disclosed token counts and `pricing.yaml`, with **no** caching discount (the
  highest the provider would charge, so the markup is conservative).
- Spend above `acceptable_markup` (default 1.3x) x list cost is counted as an
  opportunity. Spend from vendors that do not disclose model or usage is reported as
  "cannot be checked", with no dollar estimate.
- The report warns when `pricing.yaml` is older than 90 days. Prices are never fetched
  at runtime; the toolkit makes no network calls.

**Cannot tell you:** what a markup buys. User interface, SSO, data residency,
indemnities and support all have value. A markup is a question to ask the vendor.

## 4. Business case

Monthly model over `horizon_months` (default 36):

```
adoption_m   = min(1, m / ramp_months)
automated    = volume x adoption x automation_rate
labour saved = automated x handle_minutes / 60 x labour_rate
review cost  = automated x review_rate x review_minutes / 60 x labour_rate
error cost   = automated x (1 - accuracy) x (1 - review_rate x catch_rate) x cost_per_error
net_m        = labour saved - review - errors - run cost - build x maintenance% / 12
net_0        = -build cost
NPV          = sum(net_m / (1 + r)^m),  r = (1 + annual rate)^(1/12) - 1
payback      = first month with cumulative undiscounted cash flow >= 0
```

- **Tornado:** NPV with each assumption at its low and high value (from the YAML, else
  +/-20%), all others at base, sorted by swing.
- **Kill criteria:** for each assumption, with all others at base, bisection finds the
  value at which NPV = 0, within 0 to 5x the base value (0-100% for rates).

**Cannot tell you:** whether freed hours turn into cash. Labour savings are real only
if the hours are redeployed or headcount changes. Kill criteria are one-at-a-time; two
assumptions going wrong together hurt sooner.

## 5. Human-in-the-loop staffing

- Confidence scores come from a sample CSV or a beta distribution. Accuracy at each
  confidence is either equal to it (`identity`, i.e. a perfectly calibrated model) or
  interpolated from measured `(confidence, accuracy)` points.
- For each threshold `t`: items with confidence `< t` go to a reviewer.
  - review cost = reviewed items x minutes / 60 x hourly cost
  - reviewer FTE = review hours / productive hours per reviewer per day
  - undetected errors = errors among auto-approved items + errors among reviewed
    items x (1 - catch rate)
- The recommended threshold minimises review cost + undetected-error cost. Costs use
  fractional FTE so the curve is smooth; headcount is rounded up.

**Cannot tell you:** anything reliable if the model is poorly calibrated. Measure
accuracy per confidence band on a labelled sample and enter it as calibration points.

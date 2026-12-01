# AI spend review: Exemplar Widgets Inc. (fictional)

Generated 01 December 2026 23:26 UTC with ai-roi-toolkit 0.1.0.

> **Note on prices.** Token prices are ILLUSTRATIVE placeholders (pricing.yaml has illustrative: true). Replace them with your vendors' current list prices.

## Executive summary

*What are we actually getting for our AI spend?*

| | Per month | Per year | What it means |
|---|---:|---:|---|
| **Recoverable now** | $29,407 | $352,879 | Unused seats and idle pay-as-you-go GPUs |
| Already paid, sitting idle | $6,602 | $79,226 | Reserved capacity: move work onto it |
| Optimisation opportunity | $6,064 | $72,772 | Estimates: LLM levers, vendor markups |
| **Total identified** | **$42,073** | **$504,878** | Only the first line is a firm saving |

### Top actions, ranked by monthly impact

| # | Action | Per month | Type | Effort |
|---|---|---:|---|---|
| 1 | **Shut down 8 on-demand GPUs nights and weekends**. Add scheduled shutdown or scale-to-zero autoscaling outside working hours. | $14,690 | Recoverable now | low |
| 2 | **Reclaim 239 unused M365 Copilot seats**. Remove or reassign these seats before the next renewal; introduce a 30-day inactivity reclaim policy. | $7,170 | Recoverable now | low |
| 3 | **Put idle reserved/committed GPUs to work**. Move on-demand or queued work onto this capacity before buying more; reduce the commitment at renewal if it stays idle. | $4,432 | Already paid - consolidate | high |

### Also needs attention (no dollar estimate)

- **[AMBER] 2 inference GPUs look busy but are inefficient.** Profile the serving stack: increase batch size or concurrency, use a smaller GPU or MIG partition, or co-locate another model.
- **[AMBER] Cannot verify what InsightDesk AI (fictional) charges per unit of AI usage.** Require usage reporting (model and token counts) as a condition of renewal.

**Invoice exception handling assistant (example):** 3-year NPV $663,413, payback month 11; most sensitive to automation rate.

**Claims document classification (example):** auto-approve above 0.90 confidence; review 46% with 8 reviewers; expected total cost $79,119/mo.

## AI seat utilisation

*How many of the AI licences we pay for are used, and what do idle ones cost?*

- **[AMBER] Reclaim 239 unused M365 Copilot seats** ($7,170/mo, recoverable now). 239 of 1,180 seats (20%) had no activity in 30 days. Highest inactive share: Legal 38%, Marketing 26%, IT 21%. Includes 25 purchased seats never assigned to anyone. *Action:* Remove or reassign these seats before the next renewal; introduce a 30-day inactivity reclaim policy.

- **[AMBER] Reclaim 36 unused ChatGPT Enterprise seats** ($2,160/mo, recoverable now). 36 of 230 seats (16%) had no activity in 30 days. Highest inactive share: Marketing 20%, Customer Support 17%, Operations 15%. *Action:* Remove or reassign these seats before the next renewal; introduce a 30-day inactivity reclaim policy.

- **[AMBER] Reclaim 35 unused GitHub Copilot seats** ($1,365/mo, recoverable now). 35 of 512 seats (7%) had no activity in 30 days. Highest inactive share: Product 19%, Engineering 6%, IT 4%. *Action:* Remove or reassign these seats before the next renewal; introduce a 30-day inactivity reclaim policy.

- **[AMBER] Reclaim 18 unused Claude Enterprise seats** ($1,080/mo, recoverable now). 18 of 165 seats (11%) had no activity in 30 days. Highest inactive share: Finance 22%, Product 14%, Engineering 10%. *Action:* Remove or reassign these seats before the next renewal; introduce a 30-day inactivity reclaim policy.

- **[RED] 38% of M365 Copilot seats in Legal unused** ($690/mo, recoverable now; already counted elsewhere). 23 of 60 seats inactive for 30 days, costing $690 a month. Low adoption in one team usually means the tool does not fit its work, or nobody showed them how. *Action:* Ask Legal leadership whether the tool fits their work; reclaim seats or run targeted enablement.

- **[RED] 26% of M365 Copilot seats in Marketing unused** ($660/mo, recoverable now; already counted elsewhere). 22 of 86 seats inactive for 30 days, costing $660 a month. Low adoption in one team usually means the tool does not fit its work, or nobody showed them how. *Action:* Ask Marketing leadership whether the tool fits their work; reclaim seats or run targeted enablement.

![Adoption funnel](charts/seats-funnel.png)
*Each bar is a share of paid seats. The gap between Paid and Active is the reclaimable spend.*

**Seats by product**

| Product | Paid | Active | Inactive | Light | Regular | Power | Inactive % | Spend /mo | Idle /mo |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M365 Copilot | 1,180 | 941 | 239 | 354 | 375 | 212 | 20% | $35,400 | $7,170 |
| ChatGPT Enterprise | 230 | 194 | 36 | 57 | 80 | 57 | 16% | $13,800 | $2,160 |
| GitHub Copilot | 512 | 477 | 35 | 60 | 174 | 243 | 7% | $19,968 | $1,365 |
| Claude Enterprise | 165 | 147 | 18 | 47 | 55 | 45 | 11% | $9,900 | $1,080 |

**Lowest adoption: product x department (10 worst)**

| Product | Department | Paid | Inactive | Inactive % | Idle /mo |
|---|---|---:|---:|---:|---:|
| M365 Copilot | Unassigned | 25 | 25 | 100% | $750 |
| M365 Copilot | Legal | 60 | 23 | 38% | $690 |
| M365 Copilot | Marketing | 86 | 22 | 26% | $660 |
| Claude Enterprise | Finance | 18 | 4 | 22% | $240 |
| M365 Copilot | IT | 57 | 12 | 21% | $360 |
| ChatGPT Enterprise | Marketing | 64 | 13 | 20% | $780 |
| M365 Copilot | Product | 80 | 16 | 20% | $480 |
| M365 Copilot | Sales | 166 | 32 | 19% | $960 |
| GitHub Copilot | Product | 21 | 4 | 19% | $156 |
| M365 Copilot | Operations | 140 | 24 | 17% | $720 |

*Groups with fewer than 10 seats are not shown.*

## GPU utilisation

*How much of the GPU capacity we pay for does useful work?*

- **[RED] Shut down 8 on-demand GPUs nights and weekends** ($14,690/mo, recoverable now). gpu-d-0, gpu-d-1, gpu-d-2, gpu-d-3, gpu-d-4, gpu-d-5 and 2 more (node gpu-d) sat idle for 100% of off-hours (nights and weekends) while still billed by the hour. *Action:* Add scheduled shutdown or scale-to-zero autoscaling outside working hours.

- **[AMBER] Release idle on-demand GPU-hours** ($2,942/mo, recoverable now). On-demand GPUs were idle (util < 5%) for hours not covered by the off-hours schedule. *Action:* Release on-demand instances when jobs finish; set idle-timeout policies.

- **[AMBER] 4 reserved GPUs idle every weekend** ($2,171/mo, already paid - consolidate). gpu-a-4, gpu-a-5, gpu-a-6, gpu-a-7 were idle on 4 of 4 weekends observed, busy on weekdays. This capacity is already paid for, so switching it off saves nothing. *Action:* Schedule batch jobs, evaluations or dev work onto these GPUs at weekends instead of buying on-demand capacity; right-size the next reservation.

- **[AMBER] Put idle reserved/committed GPUs to work** ($4,432/mo, already paid - consolidate). Reserved or committed GPU-hours went unused. 2 GPU(s) were idle around the clock: gpu-c-6, gpu-c-7. *Action:* Move on-demand or queued work onto this capacity before buying more; reduce the commitment at renewal if it stays idle.

- **[AMBER] 2 inference GPUs look busy but are inefficient**. gpu-b-0, gpu-b-1 report 90% utilisation but only 24% SM activity: the GPU is 'on' but most of its compute is unused. *Action:* Profile the serving stack: increase batch size or concurrency, use a smaller GPU or MIG partition, or co-locate another model.

![When is the fleet idle?](charts/gpu-heatmap.png)
*Times shown in UTC. Dark cells on nights and weekends are candidates for scheduled shutdown (on-demand) or for moving batch work (reserved).*

![Busy is not the same as efficient](charts/gpu-efficiency.png)
*nvidia-smi utilisation is the share of time any kernel is running. SM active is the share of the GPU's compute units doing work. Points in the shaded corner look busy but leave most of the chip idle.*

**Per-GPU view**

| GPU | Workload | Pricing | Util % | SM % | Band | Off-hrs idle | Idle $/mo | Flags |
|---|---|---|---:|---:|---|---:|---:|---|
| gpu-d-0 | dev | on_demand | 12.6 | 7.6 | amber | 100% | $2,207 | idle nights and weekends |
| gpu-d-7 | dev | on_demand | 12.5 | 7.5 | amber | 100% | $2,207 | idle nights and weekends |
| gpu-d-1 | dev | on_demand | 13.0 | 7.8 | amber | 100% | $2,206 | idle nights and weekends |
| gpu-d-5 | dev | on_demand | 12.5 | 7.5 | amber | 100% | $2,205 | idle nights and weekends |
| gpu-d-3 | dev | on_demand | 12.9 | 7.7 | amber | 100% | $2,203 | idle nights and weekends |
| gpu-d-2 | dev | on_demand | 12.6 | 7.5 | amber | 100% | $2,202 | idle nights and weekends |
| gpu-d-4 | dev | on_demand | 12.5 | 7.5 | amber | 100% | $2,201 | idle nights and weekends |
| gpu-d-6 | dev | on_demand | 12.6 | 7.6 | amber | 100% | $2,201 | idle nights and weekends |
| gpu-c-6 | unassigned | committed | n/a | n/a | unallocated | 100% | $2,118 | idle 24/7 |
| gpu-c-7 | unassigned | committed | n/a | n/a | unallocated | 100% | $2,118 | idle 24/7 |
| gpu-a-7 | training | reserved | 58.8 | 42.6 | amber | 47% | $543 | idle weekends |
| gpu-a-6 | training | reserved | 58.9 | 42.6 | amber | 47% | $543 | idle weekends |
| gpu-a-5 | training | reserved | 58.8 | 42.6 | amber | 47% | $543 | idle weekends |
| gpu-a-4 | training | reserved | 58.9 | 42.7 | amber | 47% | $543 | idle weekends |
| gpu-c-0 | inference | committed | 25.1 | 17.6 | amber | 3% | $39 |  |
| gpu-c-4 | inference | committed | 24.9 | 17.4 | amber | 3% | $37 |  |
| gpu-c-2 | inference | committed | 25.1 | 17.6 | amber | 3% | $35 |  |
| gpu-c-1 | inference | committed | 25.0 | 17.5 | amber | 2% | $32 |  |
| gpu-c-3 | inference | committed | 25.0 | 17.5 | amber | 2% | $28 |  |
| gpu-c-5 | inference | committed | 25.0 | 17.5 | amber | 2% | $24 |  |
| gpu-b-7 | inference | reserved | 47.4 | 35.5 | ok | 0% | $0 |  |
| gpu-b-6 | inference | reserved | 47.5 | 35.6 | ok | 0% | $0 |  |
| gpu-b-5 | inference | reserved | 47.5 | 35.6 | ok | 0% | $0 |  |
| gpu-b-4 | inference | reserved | 47.6 | 35.7 | ok | 0% | $0 |  |
| gpu-a-0 | training | reserved | 86.2 | 62.1 | ok | 0% | $0 |  |
| gpu-a-1 | training | reserved | 86.1 | 62.0 | ok | 0% | $0 |  |
| gpu-a-2 | training | reserved | 85.8 | 61.8 | ok | 0% | $0 |  |
| gpu-a-3 | training | reserved | 86.0 | 61.9 | ok | 0% | $0 |  |
| gpu-b-3 | inference | reserved | 47.5 | 35.6 | ok | 0% | $0 |  |
| gpu-b-2 | inference | reserved | 47.4 | 35.5 | ok | 0% | $0 |  |
| gpu-b-1 | inference | reserved | 89.9 | 23.9 | ok | 0% | $0 | busy-inefficient |
| gpu-b-0 | inference | reserved | 89.9 | 24.0 | ok | 0% | $0 | busy-inefficient |

*Util % and SM % are time-weighted averages while allocated. Band uses the per-workload thresholds in thresholds.yaml.*

## Cost per outcome

*What does each successful result cost, by use case and model?*

- **[RED] claims-triage costs 5.1x more per resolved outcome** ($1,153/mo, optimisation opportunity (estimate); already counted elsewhere). $0.151 per success vs a median of $0.029 for other use cases. Success rate 70%, 1.5 retries per request; retries account for 60% of its spend. *Action:* Find out why requests are retried (timeouts, malformed output, rate limits) and fix the cause; review whether this use case is ready for production.

- **[AMBER] Prompt caching: estimated saving** ($1,398/mo, optimisation opportunity (estimate)). Assumption: 50% of input tokens cached. *Action:* Turn on prompt caching for repeated system prompts and context.

- **[AMBER] Prompt trimming: estimated saving** ($664/mo, optimisation opportunity (estimate)). Assumption: input tokens reduced 15%. *Action:* Trim boilerplate and unused context from prompts.

- **[AMBER] Model routing: estimated saving** ($216/mo, optimisation opportunity (estimate)). Assumption: use_case in [customer-support-chat, internal-search] and input_tokens < 4,000 -> small-model; resolution rate -2 pts. *Action:* Route simple requests to the cheaper model after an A/B test confirms quality.

- **[AMBER] Retry reduction: estimated saving** ($419/mo, optimisation opportunity (estimate)). Assumption: retries reduced 50%. 78% of retry spend is in claims-triage. *Action:* Fix the causes of retries, starting with claims-triage.

![Cost per successful outcome](charts/outcomes-cost-per-success.png)
*Failed, escalated and abandoned requests still cost money, so they are included in the numerator.*

![What-if levers](charts/outcomes-whatif.png)

**Cost per outcome by use case**

| Use case | Requests | Success rate | Retries/req | Cost /mo | $/request | $/success |
|---|---:|---:|---:|---:|---:|---:|
| claims-triage | 18,000 | 70% | 1.5 | $1,918 | $0.105 | $0.151 |
| contract-summary | 9,000 | 85% | 0.1 | $725 | $0.079 | $0.094 |
| customer-support-chat | 72,000 | 78% | 0.1 | $1,886 | $0.026 | $0.033 |
| sales-email-draft | 27,000 | 80% | 0.1 | $566 | $0.021 | $0.026 |
| internal-search | 54,000 | 82% | 0.0 | $414 | $0.008 | $0.009 |

**By use case and model**

| Use case | Model | Requests | Success rate | $/success |
|---|---|---:|---:|---:|
| claims-triage | mid-model | 18,000 | 70% | $0.151 |
| contract-summary | large-model | 9,000 | 85% | $0.094 |
| customer-support-chat | mid-model | 72,000 | 78% | $0.033 |
| sales-email-draft | mid-model | 27,000 | 80% | $0.026 |
| internal-search | small-model | 54,000 | 82% | $0.009 |

**What-if assumptions and estimated savings**

| Lever | Assumption (edit in whatif.yaml) | Saving /mo |
|---|---|---:|
| Prompt caching | 50% of input tokens cached | $1,398 |
| Prompt trimming | input tokens reduced 15% | $664 |
| Model routing | use_case in [customer-support-chat, internal-search] and input_tokens < 4,000 -> small-model; resolution rate -2 pts | $216 |
| Retry reduction | retries reduced 50% | $419 |

*Levers are applied in order, each to the result of the previous one.*

## Effective rate check

*Are we paying far above list price for the same models through intermediaries?*

- **[RED] Wordsmith Pro (fictional wrapper app) charges 8.0x list price for mid-model** ($3,367/mo, optimisation opportunity (estimate)). Effective $49.76 per 1M tokens vs list $6.22 (wrapper; used by Marketing). Spend: $4,020/mo. *Action:* Ask the vendor what the premium buys; renegotiate, or move the workload to a direct or marketplace contract if the bundled features are not needed.

- **[AMBER] Cannot verify what InsightDesk AI (fictional) charges per unit of AI usage**. $9,500/mo (wrapper): underlying model not disclosed. *Action:* Require usage reporting (model and token counts) as a condition of renewal.

![Markup over list price](charts/rates-markup.png)
*1.0x = the provider's list price for the same model and tokens.*

**Effective rate by vendor**

| Vendor | Channel | Model | Spend /mo | Paid $/1M | List $/1M | Markup | Above acceptable /mo |
|---|---|---|---:|---:|---:|---:|---:|
| Wordsmith Pro (fictional wrapper app) | wrapper | mid-model | $4,020 | $49.76 | $6.22 | 8.0x | $3,367 |
| Brightline Reseller (fictional) | reseller | small-model | $1,549 | $1.53 | $1.26 | 1.2x | $0 |
| Northfield Cloud Marketplace (fictional) | marketplace | large-model | $2,676 | $7.94 | $7.35 | 1.1x | $0 |
| Direct API account | direct | mid-model | $14,765 | $5.14 | $5.14 | 1.0x | $0 |

**Spend that cannot be checked**

| Vendor | Channel | Why | Spend /mo |
|---|---|---|---:|
| InsightDesk AI (fictional) | wrapper | underlying model not disclosed | $9,500 |

## Business case: Invoice exception handling assistant (example)

*Is this proposed use case worth funding, and what would kill it?*

![Cash flow](charts/bc-cashflow.png)

![Sensitivity](charts/bc-tornado.png)
*Each bar shows NPV with one assumption at its low or high value and everything else at base.*

**Kill criteria: the project goes NPV-negative if...**

| Assumption | Base case | NPV < 0 if it | Margin of safety |
|---|---|---|---|
| Automation rate | 60.0% | falls below 27.7% | 54% below the base case. |
| Accuracy | 94.0% | falls below 83.0% | 12% below the base case. |
| Monthly volume | 12,000 | falls below 5,530 | 54% below the base case. |
| Baseline handle time (min) | 9.0 | falls below 5.5 | 39% below the base case. |
| Loaded labour cost ($/h) | $55 | falls below $32 | 42% below the base case. |
| Cost per error | $40 | rises above $113 | 183% above the base case. |
| Human review rate | 30.0% | n/a | Not a kill risk within a plausible range (0 to 5x the base value). |
| Minutes per review | 2.0 | n/a | Not a kill risk within a plausible range (0 to 5x the base value). |
| Build cost | $250,000 | rises above $686,521 | 175% above the base case. |
| Monthly run cost | $6,000 | rises above $27,272 | 355% above the base case. |
| Annual maintenance % | 20.0% | n/a | Not a kill risk within a plausible range (0 to 5x the base value). |
| Discount rate | 10.0% | n/a | Not a kill risk within a plausible range (0 to 5x the base value). |

*Each threshold holds every other assumption at its base value.*

## Human-in-the-loop staffing: Claims document classification (example)

*Where should the auto-approve threshold sit, and how many reviewers does it need?*

![Threshold U-curve](charts/hitl-curve.png)

**Threshold sweep (every 0.05)**

| Threshold | Reviewed | Reviewers | Errors/day | Review /mo | Errors /mo | Total /mo |  |
|---:|---:|---:|---:|---:|---:|---:|---|
| 0.50 | 0% | 1 | 251.6 | $50 | $138,356 | $138,405 |  |
| 0.55 | 0% | 1 | 249.5 | $203 | $137,215 | $137,417 |  |
| 0.60 | 1% | 1 | 245.2 | $559 | $134,880 | $135,440 |  |
| 0.65 | 1% | 1 | 236.1 | $1,445 | $129,842 | $131,288 |  |
| 0.70 | 3% | 1 | 220.2 | $3,287 | $121,113 | $124,400 |  |
| 0.75 | 7% | 2 | 193.2 | $7,138 | $106,250 | $113,387 |  |
| 0.80 | 14% | 3 | 157.5 | $13,806 | $86,633 | $100,439 |  |
| 0.85 | 26% | 5 | 110.9 | $25,844 | $61,010 | $86,854 |  |
| 0.90 | 46% | 8 | 61.5 | $45,292 | $33,827 | $79,119 | <- lowest total |
| 0.95 | 74% | 13 | 24.2 | $73,072 | $13,300 | $86,372 |  |

## What these numbers cannot tell you

- Activity is not value. A seat used every day may still create little value; an idle seat is a strong signal, an active one is not proof of return.
- Seat savings arrive at renewal or true-down dates, not the day a seat is removed.
- GPU utilisation from nvidia-smi measures time busy, not work done. Treat the unused-capacity figure as a ceiling; the headline uses only fully idle hours.
- Token prices in pricing.yaml are illustrative until you replace them. LLM what-if savings are estimates under the assumptions shown, not measured results.
- Cost per outcome excludes the human cost of handling escalations and the value of partially helpful answers.
- A vendor markup can buy real things (UI, SSO, data residency, support). It is a question to ask, not proof of waste.
- Business-case outputs are only as good as their assumptions; the kill criteria show how far each one can move before the case fails.

## How each number was calculated

### Usage tiers

`inactive: active_days_30d = 0; light: 1-4; regular: 5-14; power: 15+. Seats with a blank user_id (purchased, unassigned) are inactive.`

- **Result:** inactive: 328, light: 518, regular: 684, power: 557
- Config: `seats.tiers`

### Monthly idle-seat cost

`sum(seat_cost_monthly) over seats whose tier is in reclaim_tiers`

- **Result:** $11,775
- reclaim_tiers: ['inactive']
- seats counted: 328
- paid seats: 2087
- Config: `seats.reclaim_tiers`
- Caveat: Assumes a reclaimed seat stops being billed at the next renewal or true-down. Annual contracts may only allow reductions at the anniversary date.

### GPU-hours and monthly scaling

`Each sample is weighted by the time to the GPU's next sample (gaps longer than max_sample_gap_minutes fall back to the GPU's median interval). Monthly figures = observed figure x (30.44 / days observed).`

- **Result:** 21,504 GPU-hours over 28.0 days; x1.087
- Config: `gpu.max_sample_gap_minutes`

### Idle GPU-hour cost (used in the headline)

`sum(hourly_cost x hours) over samples with gpu_util_pct < 5%, split by pricing_model, scaled to a month`

- **Result:** on-demand $17,632/mo (recoverable); reserved/committed $6,602/mo (already paid)
- Config: `gpu.idle_util_pct`
- Caveat: Only hours where the GPU was essentially doing nothing are counted, because those are the hours you can switch off. This is the conservative figure.

### Unused-capacity cost (upper bound)

`sum(hourly_cost x hours x (1 - gpu_util_pct / 100)), scaled to a month`

- **Result:** $45,244/mo (on-demand $20,928, reserved/committed $24,316)
- Caveat: gpu_util_pct is the share of time any kernel was running, not the share of the GPU's compute in use, so this figure is a rough ceiling, not a saving you can bank. A GPU at 70% util still needs to be on.

### Underutilisation bands

`Time-weighted average gpu_util_pct while allocated, compared with per-workload bands: training red < 30%, amber < 60%; inference red < 15%, amber < 40%; dev red < 10%, amber < 30%; unassigned red < 30%, amber < 60%`

- **Result:** amber: 18, ok: 12, unallocated: 2
- Config: `gpu.workloads`
- Caveat: Inference has a lower bar because serving capacity must absorb traffic peaks without breaching latency targets; some idle headroom is the price of a responsive service.

### Busy but inefficient

`Share of allocated hours with gpu_util_pct > 80 and sm_active_pct < 40; flagged when >= 50%`

- **Result:** gpu-b-0, gpu-b-1
- Config: `gpu.busy_util_pct`, `gpu.inefficient_sm_pct`
- Caveat: nvidia-smi 'utilization' reports the share of time at least one kernel is running. A single small kernel keeps it near 100% while most streaming multiprocessors sit idle. DCGM's SM-active metric measures how much of the chip is actually working.

### Off-hours idle

`Off-hours = weekdays 20:00-07:00 plus weekends (UTC). A GPU is flagged when >= 80% of its off-hours were idle.`

- **Result:** gpu-a-4, gpu-a-5, gpu-a-6, gpu-a-7, gpu-d-0, gpu-d-1, gpu-d-2, gpu-d-3, gpu-d-4, gpu-d-5, gpu-d-6, gpu-d-7
- Config: `gpu.off_hours`

### Request cost

`cost_usd from the log when present; otherwise [(input - cached) x input_price + cached x cached_price + output x output_price] / 1,000,000 x (1 + retries)`

- **Result:** $5,429.38 over 30.0 days ($5,509/mo)
- pricing as_of: 2026-11-01
- prices illustrative: True
- share costed from log: 0%
- Config: `pricing.yaml`, `outcomes.retry_replays_full_request`
- Caveat: Token prices are illustrative unless you have replaced them in pricing.yaml.

### Cost per successful outcome

`total cost of ALL requests in the slice (including failed, escalated and abandoned ones) / number of requests with outcome in [resolved]`

- **Result:** overall $0.038 per success
- Config: `outcomes.success_outcomes`
- Caveat: An escalated request may still have created value (a better-informed human). Cost per success measures efficiency, not total value delivered, and excludes the human cost of handling escalations.

### What-if savings

`Levers applied in order caching -> trimming -> routing -> retries; each saving is the cost before the lever minus the cost after it, scaled to a month. Uses token-based costs for every request with a priced model.`

- **Result:** Prompt caching: $1,398/mo; Prompt trimming: $664/mo; Model routing: $216/mo; Retry reduction: $419/mo
- routed requests: 24593
- Config: `whatif.yaml`
- Caveat: These are estimates under stated assumptions, not measured savings. Routing assumes the cheaper model handles the routed requests at a resolution rate -2 pts different; validate with an A/B test before switching.

### Markup over list price

`markup = invoiced amount / list cost, where list cost = (input_tokens x input_price + output_tokens x output_price) / 1,000,000 for the disclosed underlying model. No caching discount is assumed, so the list cost is the highest the provider would charge and the markup is conservative.`

- **Result:** Wordsmith Pro (fictional wrapper app): 8.0x; Brightline Reseller (fictional): 1.2x; Northfield Cloud Marketplace (fictional): 1.1x; Direct API account: 1.0x
- pricing as_of: 2026-11-01
- months observed: 3
- Config: `pricing.yaml`

### Spend above an acceptable markup

`excess = max(amount - 1.3 x list cost, 0), summed per vendor and divided by the number of billing months`

- **Result:** $3,367/mo
- Config: `rates.acceptable_markup`
- Caveat: Intermediaries often bundle real value: user interface, single sign-on, data residency, support, indemnities. A markup is a reason to ask what you are paying for, not proof of waste. Only the spend above the acceptable markup is counted.

### Monthly cash flow

`adoption_m = min(1, m / ramp_months); automated = volume x adoption x automation_rate; labour saved = automated x handle_min / 60 x labour_rate; review = automated x review_rate x review_min / 60 x labour_rate; errors = automated x (1 - accuracy) x (1 - review_rate x catch_rate) x cost_per_error; net = labour saved - review - errors - run cost - build x maintenance% / 12; month 0 = -build cost`

- **Result:** steady-state net $32,659/mo
- name: Invoice exception handling assistant (example)
- monthly_volume: 12000.0
- baseline_handle_minutes: 9.0
- loaded_labor_cost_hourly: 55.0
- automation_rate: 0.6
- accuracy: 0.94
- cost_per_error: 40.0
- human_review_rate: 0.3
- review_minutes: 2.0
- review_catch_rate: 0.9
- build_cost: 250000.0
- monthly_run_cost: 6000.0
- annual_maintenance_pct: 0.2
- ramp_months: 6
- discount_rate_annual: 0.1
- horizon_months: 36
- sensitivity_default_pct: 0.2
- Config: `business_case.yaml`
- Caveat: Labour savings are only real if the freed hours are redeployed or headcount changes. Count them as cash only with a plan for those hours.

### NPV and payback

`NPV = sum(net_m / (1 + r_m)^m), r_m = (1 + annual rate)^(1/12) - 1; payback = first month cumulative undiscounted cash flow >= 0`

- **Result:** NPV $663,413 over 36 months; payback month 11
- discount_rate_annual: 10.0%

### Sensitivity (tornado)

`NPV recomputed with each assumption at its low and high value, all others at base. Ranges from the YAML, else +/-20%.`

- **Result:** largest swing: Automation rate

### Kill criteria

`For each assumption, all others held at base, bisection search for the value where NPV = 0, within 0 to 5x base (0-1 for rates).`

- **Result:** Automation rate below 27.7%; Accuracy below 83.0%; Monthly volume below 5,530; Baseline handle time (min) below 5.5; Loaded labour cost ($/h) below $32; Cost per error above $113; Build cost above $686,521; Monthly run cost above $27,272
- Caveat: One-at-a-time thresholds; two assumptions going wrong together hurt sooner.

### Threshold sweep

`For threshold t: items with confidence < t go to review. reviewer FTE = volume x share reviewed x minutes / 60 / productive hours per reviewer; review cost uses fractional FTE x hourly cost. Undetected errors = sum over auto-approved items of (1 - accuracy(c)) + reviewed errors x (1 - catch rate). Accuracy(c) is interpolated from the calibration points.`

- **Result:** minimum total cost at t = 0.90: $79,119/mo, 8 reviewers (7.6 FTE), 46% reviewed
- daily volume: 4000.0
- confidence: beta (20,000 samples)
- review minutes: 1.5
- reviewer cost/h: 45.0
- cost per undetected error: 25.0
- catch rate: 0.95
- Config: `hitl.yaml`
- Caveat: Depends on the model being calibrated: if a 0.9-confidence answer is right far less than 90% of the time, measure the real accuracy per confidence band on a labelled sample and enter it as calibration points. Costs use fractional FTE; staffing in whole people costs more at low volumes.

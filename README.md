# ai-roi-toolkit

Most organisations can say what they spend on AI, but not what they get for it. This
toolkit turns licence, GPU, request-log and invoice data into a short report that shows
what is being wasted today and whether a proposed use case is worth funding.

![Executive summary of the demo report](docs/img/exec-summary.png)

*Executive summary from the demo report, run on synthetic data for a fictional company.*

## Quickstart

```bash
git clone https://github.com/jsawilowsky/ai-roi-toolkit.git && cd ai-roi-toolkit
```

```bash
pip install -e .
```

```bash
roi demo
```

`roi demo` generates seeded synthetic data for a fictional 2,000-person company, runs
every module and writes `roi-demo-output/report.html` (a single file with no external
dependencies), `report.md` and `summary.json`. It takes about 10 seconds and makes no
network calls. A pre-built copy is in [`examples/demo-report/`](examples/demo-report/report.md).

Requires Python 3.11 or later.

## What each module answers

The toolkit has two halves. **Audit** looks backward at what is being wasted today.
**Model** looks forward at whether a proposed use case is worth doing.

| Module | Command | Question it answers |
|---|---|---|
| Seat utilisation | `roi audit seats` | How many of the AI licences we pay for are used, and what do the unused ones cost each month? |
| GPU utilisation | `roi audit gpu` | How much of the GPU capacity we pay for does useful work, and where is it idle (nights, weekends, never)? |
| Cost per outcome | `roi audit outcomes` | What does each *successful* result cost by use case and model, and what would caching, routing, prompt trimming or fewer retries save? |
| Effective rate check | `roi audit rates` | For the same model, are we paying far above list price through resellers, wrapper apps or marketplaces? |
| Business case | `roi model business-case` | What are the 3-year NPV and payback of a proposed use case, which assumption matters most, and at what value does each one kill the project? |
| Human-in-the-loop staffing | `roi model hitl` | Where should the auto-approve confidence threshold sit, and how many reviewers does that need? |

`roi audit all --data-dir DIR` runs every audit whose input file is present and
produces one combined report.

### What the report contains

- **Executive summary** with three separate figures:
  - **Recoverable now:** spend that stops if you act (unused seats, idle on-demand GPUs).
  - **Already paid, sitting idle:** reserved GPU capacity. This is not cash back; the
    action is to move work onto it.
  - **Optimisation opportunity:** estimates that depend on stated assumptions.

  Below these are the top three actions ranked by monthly impact, each with an effort
  label.
- A section per module with findings, charts and tables.
- **What these numbers cannot tell you:** the limits of each metric, stated plainly.
- **How each number was calculated:** an appendix entry for every figure, giving the
  formula, the inputs used and the config keys. Every finding links to its entry.

`summary.json` carries the same results in machine-readable form, for downstream tools
such as a governance board pack. Its schema is documented in
[docs/summary-schema.md](docs/summary-schema.md).

### What the demo surfaces

The synthetic data has findings planted in it, and tests check that the report
surfaces each one:

- 38% of Microsoft 365 Copilot seats in Legal inactive.
- 4 reserved training GPUs idle every weekend.
- 2 inference GPUs at 90% "utilisation" but only 24% SM activity: busy but inefficient.
- 8 on-demand dev GPUs left running nights and weekends.
- One use case costing about 5x the others per resolved outcome, because of retries.
- A wrapper app charging about 8x list price for the same model, and one vendor that
  reports no usage at all.

## Using your own data

```bash
roi init --dir roi-config
```

```bash
roi audit all --data-dir path/to/csvs --config-dir roi-config --org "Your Company"
```

`roi init` copies the default YAML files so you can edit them:

| File | Contains |
|---|---|
| `thresholds.yaml` | Seat tiers, GPU bands per workload type, off-hours window and timezone, outcome definitions, acceptable markup, effort labels |
| `pricing.yaml` | Per-1M-token prices. **The shipped prices are illustrative placeholders. Replace them with your vendors' current list prices.** The report shows a warning while they are marked illustrative, and when they are more than 90 days old |
| `whatif.yaml` | Assumptions behind each LLM saving lever |
| `business_case.yaml` | The proposed use case: volumes, handle time, costs, accuracy, adoption ramp, discount rate |
| `hitl.yaml` | Volume, confidence distribution, calibration, reviewer cost and speed, cost of an undetected error |

## Input formats

Full column definitions are in [docs/input-formats.md](docs/input-formats.md).
Adapters for vendor exports are described in [docs/adapters.md](docs/adapters.md).

| File | One row per | Columns |
|---|---|---|
| `seats.csv` | Licence seat | `user_id` (blank = unassigned), `department`, `product`, `seat_cost_monthly`, `last_active_date`, `active_days_30d`, `prompts_30d` |
| `gpu_metrics.csv` | GPU per sample | `timestamp`, `gpu_id`, `node`, `workload_type` (training / inference / dev / unassigned), `allocated`, `gpu_util_pct`, `sm_active_pct`, `dram_active_pct`, `hourly_cost`, `pricing_model` (on_demand / reserved / committed) |
| `llm_requests.csv` | LLM request | `request_id`, `timestamp`, `use_case`, `model`, `input_tokens`, `output_tokens`, `cached_tokens`, `latency_ms`, `retries`, `outcome` (resolved / escalated / failed / abandoned), `cost_usd` (optional) |
| `invoices.csv` | Vendor x model x month | `invoice_id`, `vendor`, `channel` (direct / reseller / wrapper / marketplace), `department`, `underlying_model`, `period`, `amount_usd`, `input_tokens`, `output_tokens` |

Adapter modules in `ai_roi_toolkit.adapters` give starting points for:

- **Seats:** Microsoft 365 Copilot, ChatGPT Enterprise, Claude Team/Enterprise and
  GitHub Copilot.
- **GPUs:** the DCGM exporter (`DCGM_FI_DEV_GPU_UTIL`, `DCGM_FI_PROF_SM_ACTIVE`,
  `DCGM_FI_PROF_DRAM_ACTIVE`), nvidia-smi logs, and AWS, Azure and GCP monitoring
  exports.

Vendors change export formats, so check each column mapping against a real export
before relying on it.

## Methodology and caveats

The full method is in [docs/methodology.md](docs/methodology.md). The points that most
affect how to read the numbers:

- **Only one bucket is a firm saving.** Reserved GPU capacity is already paid for.
  LLM levers and vendor markups are estimates. The report never presents the total as
  savings.
- **Activity is not value.** An idle seat is a strong signal. An active seat is not
  proof of return. Seat savings also arrive at renewal or true-down dates, not the day
  a seat is removed.
- **GPU "utilisation" is not efficiency.** The nvidia-smi figure is the share of time
  any kernel is running, not how much of the chip is working. The headline counts only
  fully idle hours (util below 5%). The `cost x hours x (1 - util)` figure is reported
  as an upper bound, not a saving.
- **Inference gets a lower utilisation bar than training,** because serving capacity
  needs headroom to absorb traffic peaks within latency targets.
- **Cost per outcome counts every request,** including failed and abandoned ones, in
  the numerator. It does not include the human cost of escalations or the value of
  partly useful answers.
- **A vendor markup is a question, not a verdict.** Intermediaries can bundle real
  value: user interface, SSO, data residency, support. Only spend above a configurable
  acceptable markup (default 1.3x) is counted.
- **Business-case labour savings are real only if the freed hours are redeployed** or
  headcount changes. Kill criteria move one assumption at a time; two assumptions going
  wrong together hurt sooner.
- **HITL results depend on calibration.** If a 0.9-confidence answer is right far less
  than 90% of the time, measure accuracy per confidence band on a labelled sample and
  enter it as calibration points.
- **Prices are not fetched.** The toolkit makes no network calls at runtime, so it can
  run on locked-down machines with sensitive data. Keeping `pricing.yaml` current is
  your job, and the report warns when it is stale.

## Development

```bash
pip install -e ".[dev]"
```

```bash
pytest
```

```bash
ruff check . && ruff format --check .
```

The tests cover every calculation against hand-computed values. They also cover edge
cases (zero seats, missing timestamps, all-idle GPUs, empty logs, unpriced models) and
check that the demo's planted findings are detected. CI runs lint, tests on Python
3.11 to 3.13, and the end-to-end demo.

After changing the `summary.json` models, run `roi schema` to regenerate
`docs/summary.schema.json`.

## Roadmap

- Trend view: compare two runs and show which findings were resolved, persisted or are new.
- Usage-based seat products (pay-per-message plans) alongside per-seat licences.
- GPU memory-bound detection using DRAM activity, and MIG-partition awareness.
- An outcome-quality sampler that turns human-graded samples into calibration points for the HITL model.
- Excel export of the business case with live formulas, for finance teams that want to audit it in a spreadsheet.
- More adapters (Gemini for Workspace, Amazon Q, Datadog and Langfuse request logs) as export formats stabilise.

## About

Built by Select AI Advisor — independent advisory on enterprise AI deployment, ROI, and governance.

*[Bio placeholder: one or two sentences about Jack Sawilowsky and the advisory practice.]*

*[Contact link placeholder]*

## Licence

MIT. See [LICENSE](LICENSE). All data in this repository is synthetic; the company in
the demo is fictional.

"""Command-line interface: `roi audit ...`, `roi model ...`, `roi demo`."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Annotated

import typer

from . import config as cfg
from .audit import gpu, outcomes, rates, seats
from .findings import ModuleResult, fmt_usd
from .model import business_case, hitl
from .report.build import build, file_sha256
from .report.summary import InputFile, json_schema
from .schemas import GPU, INVOICES, LLM_REQUESTS, SEATS, Schema, SchemaError, load_csv

app = typer.Typer(
    help="What are we actually getting for our AI spend?",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_show_locals=False,
)
audit_app = typer.Typer(help="Backward-looking: what are we wasting today?", no_args_is_help=True)
model_app = typer.Typer(
    help="Forward-looking: is a proposed use case worth doing?", no_args_is_help=True
)
prices_app = typer.Typer(help="Inspect the token price list.", no_args_is_help=True)
app.add_typer(audit_app, name="audit")
app.add_typer(model_app, name="model")
app.add_typer(prices_app, name="prices")

OutOpt = Annotated[Path, typer.Option("--out", "-o", help="Output directory")]
ConfigDirOpt = Annotated[
    Path | None,
    typer.Option(
        "--config-dir", "-c", help="Folder with thresholds.yaml, pricing.yaml, whatif.yaml"
    ),
]
OrgOpt = Annotated[str, typer.Option("--org", help="Organisation name shown in the report")]
FormatOpt = Annotated[str, typer.Option("--format", help="Comma-separated: html,md,json")]

FILES = {
    "seats": ("seats.csv", SEATS),
    "gpu": ("gpu_metrics.csv", GPU),
    "outcomes": ("llm_requests.csv", LLM_REQUESTS),
    "rates": ("invoices.csv", INVOICES),
}


def _load(name: str, path: Path, schema: Schema, inputs: list[InputFile]):  # noqa: ANN202
    try:
        v = load_csv(path, schema)
    except SchemaError as e:
        typer.secho(f"Error: {e}", fg="red", err=True)
        raise typer.Exit(2) from e
    inputs.append(
        InputFile(
            name=name,
            path=str(path),
            sha256=file_sha256(path),
            rows_in=v.rows_in,
            rows_used=len(v.df),
        )
    )
    return v


def _run_audit(
    name: str,
    path: Path,
    config_dir: Path | None,
    inputs: list[InputFile],
) -> ModuleResult:
    th = cfg.load_thresholds(cfg.resolve("thresholds", config_dir))
    v = _load(FILES[name][1].name, path, FILES[name][1], inputs)
    if name == "seats":
        return seats.analyze(v, th)
    if name == "gpu":
        return gpu.analyze(v, th)
    pricing = cfg.load_pricing(cfg.resolve("pricing", config_dir))
    if name == "outcomes":
        wi = cfg.load_whatif(cfg.resolve("whatif", config_dir))
        return outcomes.analyze(v, pricing, wi, th)
    return rates.analyze(v, pricing, th)


def _finish(
    results: dict[str, ModuleResult],
    out: Path,
    org: str,
    config_dir: Path | None,
    inputs: list[InputFile],
    fmt: str,
) -> dict[str, Path]:
    th = cfg.load_thresholds(cfg.resolve("thresholds", config_dir))
    pricing = cfg.load_pricing(cfg.resolve("pricing", config_dir))
    formats = tuple(f.strip() for f in fmt.split(",") if f.strip())
    paths = build(
        results,
        out,
        organization=org,
        thresholds=th,
        pricing=pricing,
        inputs=inputs,
        formats=formats,
    )
    for k, p in paths.items():
        typer.echo(f"  {k:5s} {p}")
    return paths


def _print_headline(paths: dict[str, Path]) -> None:
    if "json" not in paths:
        return
    s = json.loads(paths["json"].read_text())
    h = s["headline"]
    typer.echo("")
    typer.secho("Headline (monthly)", bold=True)
    typer.echo(f"  Recoverable now:            {fmt_usd(h['recoverable_monthly_usd']):>12}")
    typer.echo(f"  Already paid, sitting idle: {fmt_usd(h['sunk_idle_monthly_usd']):>12}")
    typer.echo(
        f"  Optimisation opportunity:   {fmt_usd(h['optimization_opportunity_monthly_usd']):>12}"
    )
    typer.echo(f"  Total identified:           {fmt_usd(h['total_identified_monthly_usd']):>12}")
    by_id = {f["id"]: f for f in s["findings"]}
    if s["top_actions"]:
        typer.secho("Top actions", bold=True)
        for i, fid in enumerate(s["top_actions"], 1):
            f = by_id[fid]
            typer.echo(
                f"  {i}. {f['title']} ({fmt_usd(f['monthly_impact_usd'])}/mo, {f['effort']} effort)"
            )


def _single(name: str, data: Path, out: Path, config_dir: Path | None, org: str, fmt: str) -> None:
    inputs: list[InputFile] = []
    r = _run_audit(name, data, config_dir, inputs)
    _print_headline(_finish({name: r}, out, org, config_dir, inputs, fmt))


@audit_app.command("seats")
def audit_seats(
    data: Annotated[Path, typer.Option("--data", "-d", help="Seat CSV")],
    out: OutOpt = Path("roi-output"),
    config_dir: ConfigDirOpt = None,
    org: OrgOpt = "Your organisation",
    fmt: FormatOpt = "html,md,json",
) -> None:
    """Paid vs active seats, idle-seat cost, seats to reclaim."""
    _single("seats", data, out, config_dir, org, fmt)


@audit_app.command("gpu")
def audit_gpu(
    data: Annotated[Path, typer.Option("--data", "-d", help="GPU metrics CSV")],
    out: OutOpt = Path("roi-output"),
    config_dir: ConfigDirOpt = None,
    org: OrgOpt = "Your organisation",
    fmt: FormatOpt = "html,md,json",
) -> None:
    """Idle, underutilised, busy-but-inefficient and off-hours-idle GPUs."""
    _single("gpu", data, out, config_dir, org, fmt)


@audit_app.command("outcomes")
def audit_outcomes(
    data: Annotated[Path, typer.Option("--data", "-d", help="LLM request log CSV")],
    out: OutOpt = Path("roi-output"),
    config_dir: ConfigDirOpt = None,
    org: OrgOpt = "Your organisation",
    fmt: FormatOpt = "html,md,json",
) -> None:
    """Cost per successful outcome and what-if savings."""
    _single("outcomes", data, out, config_dir, org, fmt)


@audit_app.command("rates")
def audit_rates(
    data: Annotated[Path, typer.Option("--data", "-d", help="Invoice lines CSV")],
    out: OutOpt = Path("roi-output"),
    config_dir: ConfigDirOpt = None,
    org: OrgOpt = "Your organisation",
    fmt: FormatOpt = "html,md,json",
) -> None:
    """Effective price per 1M tokens vs list price, by vendor and channel."""
    _single("rates", data, out, config_dir, org, fmt)


def _run_all(
    data_dir: Path, config_dir: Path | None, inputs: list[InputFile]
) -> dict[str, ModuleResult]:
    results: dict[str, ModuleResult] = {}
    for name, (fname, _) in FILES.items():
        p = data_dir / fname
        if p.exists():
            results[name] = _run_audit(name, p, config_dir, inputs)
        else:
            typer.secho(f"  skipping {name}: {p} not found", fg="yellow")
    return results


@audit_app.command("all")
def audit_all(
    data_dir: Annotated[
        Path,
        typer.Option(
            "--data-dir",
            "-d",
            help="Folder with seats.csv, gpu_metrics.csv, llm_requests.csv, invoices.csv",
        ),
    ],
    out: OutOpt = Path("roi-output"),
    config_dir: ConfigDirOpt = None,
    org: OrgOpt = "Your organisation",
    fmt: FormatOpt = "html,md,json",
) -> None:
    """Run every audit whose input file is present, into one report."""
    inputs: list[InputFile] = []
    results = _run_all(data_dir, config_dir, inputs)
    if not results:
        typer.secho("No input files found.", fg="red", err=True)
        raise typer.Exit(2)
    _print_headline(_finish(results, out, org, config_dir, inputs, fmt))


@model_app.command("business-case")
def model_business_case(
    config: Annotated[Path | None, typer.Option("--config", help="Business case YAML")] = None,
    out: OutOpt = Path("roi-output"),
    org: OrgOpt = "Your organisation",
    fmt: FormatOpt = "html,md,json",
) -> None:
    """3-year NPV, payback, sensitivity and kill criteria for a proposed use case."""
    bc = cfg.load_business_case(config)
    r = business_case.analyze(bc)
    m = r.metrics
    typer.echo(
        f"{m['name']}: NPV {fmt_usd(m['npv'])}, payback "
        + (f"month {m['payback_month']}" if m["payback_month"] else "not within horizon")
    )
    _finish({"business_case": r}, out, org, None, [], fmt)


@model_app.command("hitl")
def model_hitl(
    config: Annotated[Path | None, typer.Option("--config", help="HITL staffing YAML")] = None,
    out: OutOpt = Path("roi-output"),
    org: OrgOpt = "Your organisation",
    fmt: FormatOpt = "html,md,json",
) -> None:
    """Cost-minimising auto-approve threshold and reviewer headcount."""
    h = cfg.load_hitl(config)
    r = hitl.analyze(h, base_dir=config.parent if config else None)
    m = r.metrics
    typer.echo(
        f"{m['name']}: threshold {m['recommended_threshold']:.2f}, "
        f"{m['reviewers_needed']} reviewers, {fmt_usd(m['total_cost_monthly'])}/mo"
    )
    _finish({"hitl": r}, out, org, None, [], fmt)


@prices_app.command("show")
def prices_show(
    pricing: Annotated[Path | None, typer.Option("--pricing", help="pricing.yaml")] = None,
) -> None:
    """Print the price list used as the benchmark, and how old it is."""
    p = cfg.load_pricing(pricing)
    th = cfg.load_thresholds()
    typer.echo(f"Price list as of {p.as_of} ({p.age_days()} days old), currency {p.currency}")
    if p.illustrative:
        typer.secho("ILLUSTRATIVE prices: replace with your vendors' list prices.", fg="yellow")
    if p.age_days() > th.rates.pricing_stale_days:
        typer.secho("Stale: older than rates.pricing_stale_days.", fg="yellow")
    typer.echo(f"{'model':24s} {'input/1M':>10s} {'cached/1M':>10s} {'output/1M':>10s}")
    for name, m in p.models.items():
        typer.echo(
            f"{name:24s} {m.input_per_1m:>10.2f} {m.cached_input_per_1m:>10.2f} "
            f"{m.output_per_1m:>10.2f}"
        )


@app.command("init")
def init(
    directory: Annotated[Path, typer.Option("--dir", help="Where to write the YAML files")] = Path(
        "roi-config"
    ),
) -> None:
    """Copy the default YAML configs into a folder you can edit."""
    directory.mkdir(parents=True, exist_ok=True)
    for kind, fname in cfg.DEFAULT_FILES.items():
        dest = directory / fname
        if dest.exists():
            typer.echo(f"  exists, not overwritten: {dest}")
            continue
        shutil.copy(cfg.default_path(kind), dest)
        typer.echo(f"  wrote {dest}")


@app.command("schema")
def schema(
    out: Annotated[Path, typer.Option("--out", "-o")] = Path("docs/summary.schema.json"),
) -> None:
    """Write the JSON Schema for summary.json."""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(json_schema(), indent=2) + "\n", encoding="utf-8")
    typer.echo(f"wrote {out}")


@app.command("demo")
def demo(
    out: OutOpt = Path("roi-demo-output"),
    seed: Annotated[int, typer.Option(help="Random seed for the synthetic data")] = 42,
) -> None:
    """Generate synthetic data for a fictional company and run every module."""
    from .synth.generate import COMPANY, generate

    t0 = time.perf_counter()
    data_dir, config_dir = out / "data", out / "config"
    typer.echo(f"Generating synthetic data for {COMPANY} (seed {seed}) ...")
    generate(data_dir, seed=seed)
    config_dir.mkdir(parents=True, exist_ok=True)
    for kind, fname in cfg.DEFAULT_FILES.items():
        shutil.copy(cfg.default_path(kind), config_dir / fname)
    typer.echo("Running audits and models ...")
    inputs: list[InputFile] = []
    results = _run_all(data_dir, config_dir, inputs)
    results["business_case"] = business_case.analyze(
        cfg.load_business_case(config_dir / "business_case.yaml")
    )
    results["hitl"] = hitl.analyze(cfg.load_hitl(config_dir / "hitl.yaml"), base_dir=config_dir)
    typer.echo("Writing report ...")
    paths = _finish(results, out, COMPANY, config_dir, inputs, "html,md,json")
    _print_headline(paths)
    typer.echo(f"\nDone in {time.perf_counter() - t0:.1f}s. Open {paths['html']}")


def main() -> None:  # pragma: no cover
    app()


if __name__ == "__main__":  # pragma: no cover
    main()

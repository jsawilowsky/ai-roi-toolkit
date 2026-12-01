import json
import re
import time

import pandas as pd
from typer.testing import CliRunner

from ai_roi_toolkit.cli import app
from ai_roi_toolkit.report.summary import Summary

runner = CliRunner()


def test_demo_end_to_end(tmp_path):
    out = tmp_path / "demo"
    t0 = time.perf_counter()
    res = runner.invoke(app, ["demo", "--out", str(out)])
    elapsed = time.perf_counter() - t0
    assert res.exit_code == 0, res.output
    assert elapsed < 120
    for name in ("report.html", "report.md", "summary.json", "charts/seats-funnel.png"):
        assert (out / name).exists(), name

    html = (out / "report.html").read_text()
    # Self-contained: no external scripts, stylesheets, images or fonts.
    assert not re.search(r'<(script|link|img)[^>]+(src|href)="https?://', html)
    assert "@import" not in html
    assert "How each number was calculated" in html
    # Every finding's calculation link resolves to an appendix entry.
    s = Summary.model_validate(json.loads((out / "summary.json").read_text()))
    for f in s.findings:
        assert f'id="{f.calc_ref}"' in html
    assert len(s.top_actions) == 3
    h = s.headline
    assert h.total_identified_monthly_usd == round(
        h.recoverable_monthly_usd
        + h.sunk_idle_monthly_usd
        + h.optimization_opportunity_monthly_usd,
        2,
    )
    assert set(s.modules) == {"seats", "gpu", "outcomes", "rates", "business_case", "hitl"}


def test_audit_seats_single(tmp_path):
    p = tmp_path / "seats.csv"
    pd.DataFrame(
        {
            "user_id": ["a", "b"],
            "department": ["X", "X"],
            "product": ["P", "P"],
            "seat_cost_monthly": [10, 10],
            "last_active_date": ["", "2026-10-01"],
            "active_days_30d": [0, 20],
            "prompts_30d": [0, 100],
        }
    ).to_csv(p, index=False)
    res = runner.invoke(app, ["audit", "seats", "--data", str(p), "--out", str(tmp_path / "o")])
    assert res.exit_code == 0, res.output
    s = json.loads((tmp_path / "o" / "summary.json").read_text())
    assert s["headline"]["recoverable_monthly_usd"] == 10


def test_audit_missing_column_exits_cleanly(tmp_path):
    p = tmp_path / "seats.csv"
    p.write_text("user_id,product\na,P\n")
    res = runner.invoke(app, ["audit", "seats", "--data", str(p), "--out", str(tmp_path / "o")])
    assert res.exit_code == 2
    assert "missing required column" in res.output


def test_audit_all_with_no_files(tmp_path):
    res = runner.invoke(
        app, ["audit", "all", "--data-dir", str(tmp_path), "--out", str(tmp_path / "o")]
    )
    assert res.exit_code == 2


def test_empty_csv_file(tmp_path):
    p = tmp_path / "llm_requests.csv"
    p.write_text("")
    res = runner.invoke(app, ["audit", "outcomes", "--data", str(p), "--out", str(tmp_path / "o")])
    assert res.exit_code == 0, res.output
    s = json.loads((tmp_path / "o" / "summary.json").read_text())
    assert s["modules"]["outcomes"]["status"] == "skipped"


def test_model_commands(tmp_path):
    res = runner.invoke(app, ["model", "business-case", "--out", str(tmp_path / "bc")])
    assert res.exit_code == 0, res.output
    assert "NPV" in res.output
    res = runner.invoke(app, ["model", "hitl", "--out", str(tmp_path / "h")])
    assert res.exit_code == 0, res.output
    assert (tmp_path / "h" / "report.html").exists()


def test_init_and_prices(tmp_path):
    res = runner.invoke(app, ["init", "--dir", str(tmp_path / "cfg")])
    assert res.exit_code == 0
    assert (tmp_path / "cfg" / "thresholds.yaml").exists()
    res = runner.invoke(app, ["prices", "show"])
    assert res.exit_code == 0
    assert "ILLUSTRATIVE" in res.output

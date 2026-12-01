import json
import math

import numpy as np

from ai_roi_toolkit.findings import Finding, rank_actions
from ai_roi_toolkit.report.build import clean, headline
from ai_roi_toolkit.report.summary import json_schema


def f(id, amt, kind="recoverable", effort="low", counted=True):
    return Finding(
        id=id,
        module="seats",
        kind="seat_reclaim",
        severity="amber",
        title=id,
        detail="",
        action="",
        monthly_impact_usd=amt,
        impact_type=kind,
        effort=effort,
        calc_ref="x",
        counted_in_headline=counted,
    )


def test_headline_buckets_and_no_double_counting():
    fs = [
        f("a", 100),
        f("b", 50, "sunk"),
        f("c", 25, "opportunity"),
        f("d", 1000, counted=False),
        f("e", 0, "none"),
    ]
    h = headline(fs)
    assert h.recoverable_monthly_usd == 100
    assert h.sunk_idle_monthly_usd == 50
    assert h.optimization_opportunity_monthly_usd == 25
    assert h.total_identified_monthly_usd == 175
    assert h.recoverable_annual_usd == 1200


def test_rank_actions():
    fs = [
        f("small", 10),
        f("tie-high", 50, effort="high"),
        f("tie-low", 50),
        f("big", 500),
        f("hidden", 999, counted=False),
    ]
    assert [x.id for x in rank_actions(fs, 3)] == ["big", "tie-low", "tie-high"]


def test_rank_actions_empty():
    assert rank_actions([], 3) == []


def test_clean():
    out = clean(
        {"a": np.int64(3), "b": np.float64(float("nan")), "c": [np.bool_(True)], "d": math.inf}
    )
    assert out == {"a": 3, "b": None, "c": [True], "d": None}
    json.dumps(out)


def test_schema_doc_in_sync():
    from pathlib import Path

    p = Path(__file__).parent.parent / "docs" / "summary.schema.json"
    assert json.loads(p.read_text()) == json_schema(), "run: roi schema"

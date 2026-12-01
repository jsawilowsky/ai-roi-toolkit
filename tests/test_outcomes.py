import numpy as np
import pytest

from ai_roi_toolkit.audit import outcomes
from ai_roi_toolkit.config import WhatIf
from conftest import request_frame


def test_token_cost_hand_computed(pricing):
    df = request_frame(
        [{"input_tokens": 1000, "cached_tokens": 200, "output_tokens": 100, "retries": 1}]
    )
    per_attempt = (800 * 3.0 + 200 * 0.3 + 100 * 15.0) / 1e6
    assert outcomes.token_cost(df, pricing, replay_retries=False).iloc[0] == pytest.approx(
        per_attempt
    )
    assert outcomes.token_cost(df, pricing).iloc[0] == pytest.approx(2 * per_attempt)


def test_cached_cannot_exceed_input(pricing):
    df = request_frame([{"input_tokens": 100, "cached_tokens": 500, "output_tokens": 0}])
    assert outcomes.token_cost(df, pricing).iloc[0] == pytest.approx(100 * 0.3 / 1e6)


def test_logged_cost_overrides(pricing, whatif_off, thresholds):
    df = request_frame([{"cost_usd": 1.0}, {"cost_usd": None}])
    r = outcomes.analyze(df, pricing, whatif_off, thresholds)
    computed = (1000 * 3 + 100 * 15) / 1e6
    assert r.metrics["total_cost_observed"] == pytest.approx(1.0 + computed)
    assert r.metrics["cost_from_log_share"] == 0.5


def test_cost_per_success_includes_failures(pricing, whatif_off, thresholds):
    df = request_frame(
        [
            {"cost_usd": 1.0, "outcome": "resolved"},
            {"cost_usd": 1.0, "outcome": "failed"},
            {"cost_usd": 2.0, "outcome": "abandoned"},
            {"cost_usd": 0.0, "outcome": "escalated"},
        ]
    )
    r = outcomes.analyze(df, pricing, whatif_off, thresholds)
    row = r.tables["by_use_case"].iloc[0]
    assert row["cost_per_success"] == pytest.approx(4.0)
    assert row["success_rate"] == pytest.approx(0.25)


def test_zero_successes_gives_nan_not_crash(pricing, whatif_off, thresholds):
    df = request_frame([{"outcome": "failed"}, {"outcome": "abandoned"}])
    r = outcomes.analyze(df, pricing, whatif_off, thresholds)
    assert np.isnan(r.tables["by_use_case"]["cost_per_success"].iloc[0])
    assert r.metrics["cost_per_success_overall"] is None


def test_empty_log(pricing, whatif_off, thresholds):
    r = outcomes.analyze(request_frame([{}]).iloc[0:0], pricing, whatif_off, thresholds)
    assert r.skipped
    assert r.metrics["requests"] == 0


def test_unpriced_model_excluded_with_note(pricing, whatif_off, thresholds):
    df = request_frame([{"model": "mystery"}, {"model": "mid"}])
    r = outcomes.analyze(df, pricing, whatif_off, thresholds)
    assert r.metrics["requests"] == 1
    assert any("mystery" in n for n in r.notes)


def test_missing_timestamps(pricing, whatif_off, thresholds):
    df = request_frame([{"timestamp": None}, {"timestamp": None}])
    r = outcomes.analyze(df, pricing, whatif_off, thresholds)
    assert r.metrics["monthly_scale_factor"] == pytest.approx(1.0)
    assert any("timestamp" in n for n in r.notes)


def test_caching_lever(pricing, whatif_off):
    df = request_frame([{"input_tokens": 1000, "cached_tokens": 0, "output_tokens": 0}])
    wi = whatif_off.model_copy(
        update={
            "caching": whatif_off.caching.model_copy(
                update={"enabled": True, "target_cached_share": 0.5}
            )
        }
    )
    table, detail = outcomes.what_if(df, pricing, wi, replay=True)
    before = 1000 * 3.0 / 1e6
    after = (500 * 3.0 + 500 * 0.3) / 1e6
    assert table.set_index("lever").loc["Prompt caching", "saving"] == pytest.approx(before - after)


def test_levers_are_sequential_and_add_up(pricing):
    df = request_frame(
        [
            {"use_case": "chat", "input_tokens": 500, "retries": 2},
            {"use_case": "chat", "input_tokens": 9000, "retries": 0},
            {"use_case": "other", "input_tokens": 500, "retries": 1},
        ]
    )
    wi = WhatIf.model_validate(
        {"routing": {"cheap_model": "small", "use_cases": ["chat"], "max_input_tokens": 1000}}
    )
    table, detail = outcomes.what_if(df, pricing, wi, replay=True)
    assert table["saving"].sum() == pytest.approx(detail["baseline_cost"] - detail["final_cost"])
    assert detail["routed_requests"] == 1
    assert (table["saving"] >= 0).all()


def test_routing_to_unknown_model_raises(pricing):
    df = request_frame([{"use_case": "chat", "input_tokens": 10}])
    wi = WhatIf.model_validate({"routing": {"cheap_model": "nope", "use_cases": ["chat"]}})
    with pytest.raises(ValueError, match="nope"):
        outcomes.what_if(df, pricing, wi, replay=True)


def test_hotspot_detected(pricing, whatif_off, thresholds):
    rows = []
    for uc in ("a", "b", "c"):
        rows += [{"use_case": uc, "cost_usd": 1.0}] * 4
    rows += [{"use_case": "bad", "cost_usd": 1.0, "retries": 4, "outcome": "resolved"}]
    rows += [{"use_case": "bad", "cost_usd": 1.0, "outcome": "failed"}] * 4
    r = outcomes.analyze(request_frame(rows), pricing, whatif_off, thresholds)
    hot = [f for f in r.findings if f.kind == "llm_hotspot"]
    assert len(hot) == 1
    assert hot[0].evidence["use_case"] == "bad"
    assert hot[0].evidence["ratio_to_median"] == pytest.approx(5.0)
    assert not hot[0].counted_in_headline

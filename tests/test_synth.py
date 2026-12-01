"""The demo data must contain the findings the README promises."""

import pytest

from ai_roi_toolkit import config as C
from ai_roi_toolkit.audit import gpu, outcomes, rates, seats
from ai_roi_toolkit.schemas import GPU, INVOICES, LLM_REQUESTS, SEATS, load_csv
from ai_roi_toolkit.synth.generate import generate


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    return generate(tmp_path_factory.mktemp("demo"))


def test_reproducible(tmp_path, demo):
    again = generate(tmp_path)
    for k in demo:
        assert demo[k].read_bytes() == again[k].read_bytes()


def test_legal_copilot_38pct_inactive(demo):
    r = seats.analyze(load_csv(demo["seats"], SEATS), C.Thresholds())
    d = r.tables["by_product_department"].set_index(["product", "department"])
    assert d.loc[("M365 Copilot", "Legal"), "inactive_share"] == pytest.approx(0.38, abs=0.01)
    assert any(f.id == "seats-hotspot-m365-copilot-legal" for f in r.findings)


def test_gpu_planted_findings(demo):
    r = gpu.analyze(load_csv(demo["gpu_metrics"], GPU), C.Thresholds())
    by_id = {f.id: f for f in r.findings}
    weekend = by_id["gpu-committed-offhours"]
    assert weekend.evidence["gpus"] == [f"gpu-a-{i}" for i in range(4, 8)]
    assert "every weekend" in weekend.title
    assert r.metrics["inefficient_gpus"] == ["gpu-b-0", "gpu-b-1"]
    assert by_id["gpu-offhours-ondemand"].evidence["nodes"] == ["gpu-d"]
    assert set(by_id["gpu-committed-idle"].evidence["always_idle_gpus"]) == {"gpu-c-6", "gpu-c-7"}


def test_claims_triage_about_5x(demo):
    r = outcomes.analyze(
        load_csv(demo["llm_requests"], LLM_REQUESTS),
        C.load_pricing(),
        C.load_whatif(),
        C.Thresholds(),
    )
    hot = [f for f in r.findings if f.kind == "llm_hotspot"]
    assert [f.evidence["use_case"] for f in hot] == ["claims-triage"]
    assert 4.5 <= hot[0].evidence["ratio_to_median"] <= 5.5


def test_wrapper_markup_and_unverifiable(demo):
    r = rates.analyze(load_csv(demo["invoices"], INVOICES), C.load_pricing(), C.Thresholds())
    top = r.tables["by_vendor"].iloc[0]
    assert top["channel"] == "wrapper"
    assert top["markup"] == pytest.approx(8.0, rel=0.01)
    assert len(r.tables["unverifiable"]) == 1

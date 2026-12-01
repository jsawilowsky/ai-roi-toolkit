import pytest
import yaml
from pydantic import ValidationError

from ai_roi_toolkit import config as cfg


def test_defaults_load():
    th = cfg.load_thresholds()
    assert th.gpu.workloads["inference"].red_below_pct < th.gpu.workloads["training"].red_below_pct
    assert cfg.load_pricing().illustrative is True
    assert cfg.load_whatif().routing.cheap_model in cfg.load_pricing().models
    cfg.load_business_case()
    cfg.load_hitl()


def test_defaults_match_model_defaults():
    # The YAML shipped to users and the pydantic defaults must agree.
    assert cfg.load_thresholds() == cfg.Thresholds()


def test_unknown_key_rejected(tmp_path):
    p = tmp_path / "thresholds.yaml"
    p.write_text(yaml.safe_dump({"seats": {"teirs": {}}}))
    with pytest.raises(ValidationError):
        cfg.load_thresholds(p)


def test_negative_price_rejected(tmp_path):
    p = tmp_path / "pricing.yaml"
    p.write_text(
        yaml.safe_dump(
            {
                "as_of": "2026-01-01",
                "models": {"m": {"input_per_1m": -1, "cached_input_per_1m": 0, "output_per_1m": 0}},
            }
        )
    )
    with pytest.raises(ValidationError):
        cfg.load_pricing(p)


def test_band_order_enforced():
    with pytest.raises(ValidationError):
        cfg.WorkloadThresholds(red_below_pct=50, amber_below_pct=20)


def test_resolve_prefers_config_dir(tmp_path):
    (tmp_path / "pricing.yaml").write_text("x")
    assert cfg.resolve("pricing", tmp_path) == tmp_path / "pricing.yaml"
    assert cfg.resolve("whatif", tmp_path) == cfg.default_path("whatif")


def test_top_level_must_be_mapping(tmp_path):
    p = tmp_path / "t.yaml"
    p.write_text("- a\n- b\n")
    with pytest.raises(ValueError):
        cfg.load_thresholds(p)

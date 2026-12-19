from pathlib import Path

import pytest
import yaml

from app.core.app_config import ConfigError, load_app_config

REPO_CONFIG = Path(__file__).resolve().parents[3] / "config"


def _copy_config(tmp_path: Path, **overrides: dict) -> Path:
    for name in ("legal_corpus.yaml", "analysis.yaml", "scoring.yaml"):
        data = yaml.safe_load((REPO_CONFIG / name).read_text(encoding="utf-8"))
        if name in overrides:
            overrides[name](data)
        (tmp_path / name).write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return tmp_path


def test_repository_config_is_valid() -> None:
    config = load_app_config(REPO_CONFIG)
    assert config.analysis.budget.monthly_usd == 10.0
    assert len(config.corpus.acts) >= 20


def test_weights_must_sum_to_one(tmp_path: Path) -> None:
    def break_weights(data: dict) -> None:
        data["weights"]["urgency"] = 0.5

    with pytest.raises(ConfigError, match="must sum to 1.0"):
        load_app_config(_copy_config(tmp_path, **{"scoring.yaml": break_weights}))


def test_enabled_act_requires_verified_eli(tmp_path: Path) -> None:
    def enable_unverified(data: dict) -> None:
        act = data["corpus"]["acts"][-1]
        assert act["eli_id"] is None
        act["enabled"] = True

    with pytest.raises(ConfigError, match="no verified eli_id"):
        load_app_config(_copy_config(tmp_path, **{"legal_corpus.yaml": enable_unverified}))


def test_missing_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_app_config(tmp_path)


def test_unknown_enabled_analysis_is_rejected(tmp_path: Path) -> None:
    def enable_unknown(data: dict) -> None:
        data["enabled_analyses"] = ["NOT_A_TYPE"]

    with pytest.raises(ConfigError, match="unknown issue types"):
        load_app_config(_copy_config(tmp_path, **{"analysis.yaml": enable_unknown}))


def test_rubrics_need_all_anchor_points(tmp_path: Path) -> None:
    def break_rubric(data: dict) -> None:
        del data["rubrics"]["scope"]["anchors"][5]

    with pytest.raises(ConfigError, match="anchors 0, 5 and 10"):
        load_app_config(_copy_config(tmp_path, **{"scoring.yaml": break_rubric}))


def test_phase_a_models_are_priced() -> None:
    config = load_app_config(REPO_CONFIG)
    for key in ("deepseek/deepseek-flash", "deepseek/deepseek-v4-pro"):
        assert key in config.analysis.pricing
    assert set(config.scoring.rubrics) == set(config.scoring.weights.model_dump())

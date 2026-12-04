"""Configuration contract tests (spec R-26, R-09, R-02)."""

from __future__ import annotations

import pytest
from conftest import make_config

from views_dhurb.model.dhurb_config import ConfigError, DhurbConfig

TOP_LEVEL_KEYS = [
    "name",
    "algorithm",
    "level",
    "creator",
    "regression_targets",
    "regression_sample_metrics",
    "steps",
    "time_steps",
    "rolling_origin_stride",
    "prediction_format",
    "skip_predictions_delivery",
    "features",
    "n_samples",
    "seed",
    "min_positive_rows",
    "early_stopping_months",
    "classifier",
    "head",
]
CLASSIFIER_KEYS = [
    "max_depth",
    "learning_rate",
    "subsample",
    "max_estimators",
    "early_stopping_rounds",
    "n_jobs",
    "eval_metric",
    "scale_pos_weight",
]
HEAD_KEYS = ["learning_rate", "max_stages", "base_max_depth", "early_stopping_rounds", "score"]


# 🟩 green -------------------------------------------------------------------------------


def test_valid_configuration_is_accepted():
    cfg = DhurbConfig.from_mapping(make_config())
    assert cfg.regression_targets == ("lr_sb_best", "lr_ns_best", "lr_os_best")
    assert cfg.steps == (1, 2, 3)
    assert cfg.classifier.eval_metric == "logloss"
    assert cfg.head.score == "CRPScore"


def test_unknown_top_level_keys_are_ignored():
    """The pipeline's configuration carries keys that are not Dhurb's."""
    DhurbConfig.from_mapping(make_config(deployment_status="shadow", maturity="draft"))


def test_platform_steps_1_to_36_are_accepted():
    DhurbConfig.from_mapping(make_config(steps=list(range(1, 37)), time_steps=36))


# 🟫 beige -------------------------------------------------------------------------------


@pytest.mark.parametrize("key", TOP_LEVEL_KEYS)
def test_each_missing_top_level_key_is_refused_by_name(key):
    config = make_config()
    del config[key]
    with pytest.raises(ConfigError, match=f"'{key}' is missing"):
        DhurbConfig.from_mapping(config)


@pytest.mark.parametrize("key", CLASSIFIER_KEYS)
def test_each_missing_classifier_key_is_refused_by_name(key):
    config = make_config()
    del config["classifier"][key]
    with pytest.raises(ConfigError, match=rf"\['classifier'\]: required key '{key}'"):
        DhurbConfig.from_mapping(config)


@pytest.mark.parametrize("key", HEAD_KEYS)
def test_each_missing_head_key_is_refused_by_name(key):
    config = make_config()
    del config["head"][key]
    with pytest.raises(ConfigError, match=rf"\['head'\]: required key '{key}'"):
        DhurbConfig.from_mapping(config)


@pytest.mark.parametrize(
    "key, value",
    [
        ("name", ""),
        ("algorithm", "HurdleModel"),
        ("level", "admin1"),
        ("level", "CM"),
        ("creator", 3),
        ("regression_targets", []),
        ("regression_targets", "lr_sb_best"),
        ("regression_targets", ["lr_sb_best", "lr_sb_best"]),
        ("regression_sample_metrics", []),
        ("steps", [1, 2]),
        ("steps", [0, 1, 2]),
        ("steps", [1, 3, 2]),
        ("time_steps", 0),
        ("time_steps", True),
        ("rolling_origin_stride", 2),
        ("prediction_format", "dataframe"),
        ("skip_predictions_delivery", "yes"),
        ("features", []),
        ("features", [1, 2]),
        ("n_samples", 0),
        ("n_samples", 1.5),
        ("n_samples", True),
        ("seed", -1),
        ("seed", 1.0),
        ("min_positive_rows", 0),
        ("early_stopping_months", 0),
        ("classifier", "xgb"),
        ("head", None),
    ],
)
def test_invalid_top_level_values_are_refused_by_name(key, value):
    with pytest.raises(ConfigError, match=f"'{key}'"):
        DhurbConfig.from_mapping(make_config(**{key: value}))


@pytest.mark.parametrize(
    "part, key, value",
    [
        ("classifier", "max_depth", 0),
        ("classifier", "learning_rate", 0),
        ("classifier", "subsample", 1.5),
        ("classifier", "subsample", 0),
        ("classifier", "max_estimators", 2.0),
        ("classifier", "early_stopping_rounds", 0),
        ("classifier", "n_jobs", 0),
        ("head", "learning_rate", -0.1),
        ("head", "max_stages", 0),
        ("head", "base_max_depth", 0),
        ("head", "early_stopping_rounds", None),
    ],
)
def test_invalid_learner_values_are_refused_by_name(part, key, value):
    config = make_config()
    config[part][key] = value
    with pytest.raises(ConfigError, match=f"'{key}'"):
        DhurbConfig.from_mapping(config)


def test_non_mapping_configuration_is_refused():
    with pytest.raises(ConfigError, match="must be a dict"):
        DhurbConfig.from_mapping([("name", "x")])


def test_admin1_level_refusal_explains_the_missing_frames_level():
    with pytest.raises(ConfigError, match="views-frames"):
        DhurbConfig.from_mapping(make_config(level="admin1"))


# 🟥 red ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "key, value",
    [
        ("eval_metric", "auc"),
        ("eval_metric", "error"),
        ("scale_pos_weight", 10),
        ("scale_pos_weight", 1.0),
        ("scale_pos_weight", True),
    ],
)
def test_classifier_settings_that_distort_p_are_refused(key, value):
    """R-09: early stopping on log loss only; no class reweighting."""
    config = make_config()
    config["classifier"][key] = value
    with pytest.raises(ConfigError, match=f"'{key}'"):
        DhurbConfig.from_mapping(config)


@pytest.mark.parametrize("extra", ["sample_weight", "class_weight", "max_delta_step", "objective"])
def test_classifier_keys_outside_the_contract_are_refused(extra):
    """Class weighting or another objective cannot be passed through the classifier dict."""
    config = make_config()
    config["classifier"][extra] = 1
    with pytest.raises(ConfigError, match="does not accept"):
        DhurbConfig.from_mapping(config)


@pytest.mark.parametrize("score", ["LogScore", "crpscore", "CRPS"])
def test_head_score_other_than_crps_is_refused(score):
    """R-02 / OD-2: the head is trained on CRPS."""
    config = make_config()
    config["head"]["score"] = score
    with pytest.raises(ConfigError, match="'score'"):
        DhurbConfig.from_mapping(config)


def test_head_keys_outside_the_contract_are_refused():
    config = make_config()
    config["head"]["Dist"] = "Normal"
    with pytest.raises(ConfigError, match="does not accept"):
        DhurbConfig.from_mapping(config)

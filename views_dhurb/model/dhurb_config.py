"""The Dhurb configuration contract (spec §7.4, R-26)."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

LEVELS = ("cm", "pgm")
ALGORITHM = "DhurbModel"
PREDICTION_FORMAT = "prediction_frame"
ROLLING_ORIGIN_STRIDE = 1
CLASSIFIER_EVAL_METRIC = "logloss"
CLASSIFIER_SCALE_POS_WEIGHT = 1
HEAD_SCORE = "CRPScore"


class ConfigError(ValueError):
    """A Dhurb configuration is missing a key or holds an invalid value."""


def _fail(message: str) -> None:
    logger.error(message)
    raise ConfigError(message)


def _require(config: Mapping[str, Any], key: str, where: str = "") -> Any:
    if key not in config:
        _fail(f"Dhurb configuration{where}: required key '{key}' is missing.")
    return config[key]


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _positive_int(config: Mapping[str, Any], key: str, where: str = "") -> int:
    value = _require(config, key, where)
    if not _is_int(value) or value < 1:
        _fail(f"Dhurb configuration{where}: '{key}' must be a positive int, got {value!r}.")
    return value


def _positive_number(config: Mapping[str, Any], key: str, where: str = "") -> float:
    value = _require(config, key, where)
    if not _is_number(value) or not value > 0:
        _fail(f"Dhurb configuration{where}: '{key}' must be a positive number, got {value!r}.")
    return float(value)


def _string(config: Mapping[str, Any], key: str) -> str:
    value = _require(config, key)
    if not isinstance(value, str) or not value:
        _fail(f"Dhurb configuration: '{key}' must be a non-empty string, got {value!r}.")
    return value


def _string_list(config: Mapping[str, Any], key: str) -> tuple[str, ...]:
    value = _require(config, key)
    if (
        not isinstance(value, (list, tuple))
        or not value
        or not all(isinstance(v, str) and v for v in value)
    ):
        _fail(f"Dhurb configuration: '{key}' must be a non-empty list of strings, got {value!r}.")
    if len(set(value)) != len(value):
        _fail(f"Dhurb configuration: '{key}' has duplicate entries: {list(value)!r}.")
    return tuple(value)


def _exact(config: Mapping[str, Any], key: str, allowed: Any, where: str = "") -> Any:
    value = _require(config, key, where)
    if type(value) is not type(allowed) or value != allowed:
        _fail(
            f"Dhurb configuration{where}: '{key}' must be {allowed!r}, got {value!r}."
        )
    return value


def _sub_dict(config: Mapping[str, Any], key: str, allowed_keys: frozenset[str]) -> Mapping:
    value = _require(config, key)
    if not isinstance(value, Mapping):
        _fail(f"Dhurb configuration: '{key}' must be a dict, got {type(value).__name__}.")
    unknown = sorted(set(value) - allowed_keys)
    if unknown:
        _fail(
            f"Dhurb configuration: '{key}' has keys Dhurb does not accept: {unknown}. "
            f"Accepted keys: {sorted(allowed_keys)}."
        )
    return value


@dataclass(frozen=True)
class ClassifierParams:
    """XGBoost occurrence-classifier settings (R-09). All are declared; none default."""

    max_depth: int
    learning_rate: float
    subsample: float
    max_estimators: int
    early_stopping_rounds: int
    n_jobs: int
    eval_metric: str
    scale_pos_weight: int

    KEYS = frozenset(
        {
            "max_depth",
            "learning_rate",
            "subsample",
            "max_estimators",
            "early_stopping_rounds",
            "n_jobs",
            "eval_metric",
            "scale_pos_weight",
        }
    )

    @classmethod
    def from_mapping(cls, config: Mapping[str, Any]) -> ClassifierParams:
        d = _sub_dict(config, "classifier", cls.KEYS)
        where = " ['classifier']"
        subsample = _positive_number(d, "subsample", where)
        if subsample > 1:
            _fail(f"Dhurb configuration{where}: 'subsample' must be in (0, 1], got {subsample}.")
        return cls(
            max_depth=_positive_int(d, "max_depth", where),
            learning_rate=_positive_number(d, "learning_rate", where),
            subsample=subsample,
            max_estimators=_positive_int(d, "max_estimators", where),
            early_stopping_rounds=_positive_int(d, "early_stopping_rounds", where),
            n_jobs=_positive_int(d, "n_jobs", where),
            eval_metric=_exact(d, "eval_metric", CLASSIFIER_EVAL_METRIC, where),
            scale_pos_weight=_exact(d, "scale_pos_weight", CLASSIFIER_SCALE_POS_WEIGHT, where),
        )


@dataclass(frozen=True)
class HeadParams:
    """NGBoost lognormal intensity-head settings (R-02). All are declared; none default."""

    learning_rate: float
    max_stages: int
    base_max_depth: int
    early_stopping_rounds: int
    score: str

    KEYS = frozenset(
        {"learning_rate", "max_stages", "base_max_depth", "early_stopping_rounds", "score"}
    )

    @classmethod
    def from_mapping(cls, config: Mapping[str, Any]) -> HeadParams:
        d = _sub_dict(config, "head", cls.KEYS)
        where = " ['head']"
        return cls(
            learning_rate=_positive_number(d, "learning_rate", where),
            max_stages=_positive_int(d, "max_stages", where),
            base_max_depth=_positive_int(d, "base_max_depth", where),
            early_stopping_rounds=_positive_int(d, "early_stopping_rounds", where),
            score=_exact(d, "score", HEAD_SCORE, where),
        )


@dataclass(frozen=True)
class DhurbConfig:
    """The validated, immutable settings of one Dhurb run.

    Purpose:
        The single owner of which keys a Dhurb run must declare and which values they may
        take (spec R-26, ADR-009). Everything downstream reads settings from here, never
        from the raw dict.

    Non-goals:
        Does not supply defaults for semantic keys, and does not check keys the platform
        owns beyond what R-26 lists. Keys it does not know at the top level are ignored,
        because the pipeline's configuration carries many keys that are not Dhurb's.

    Assumptions:
        The input is the run's merged configuration as a mapping of plain Python values.

    Guarantees:
        A constructed ``DhurbConfig`` satisfies every rule in R-26: targets and features are
        non-empty lists without duplicates; ``steps`` is exactly ``1 .. time_steps``; the
        classifier's early-stopping metric is log loss and ``scale_pos_weight`` is 1; the
        head's score is CRPS. The ``classifier`` and ``head`` dicts may hold no other keys,
        so class weighting or another score cannot be smuggled in.

    Failure:
        Raises ``ConfigError`` naming the first key that is missing or invalid, after
        logging the same message at ERROR. Nothing has been fitted or read at that point.

    Caller note:
        ``steps`` is not forced to 36. The platform's runs use 1..36 (R-26); tests use
        fewer steps to stay fast. The benchmark comparison also needs ``n_samples`` = 128
        (R-14); that is the run's declaration to make, not this contract's.
    """

    name: str
    algorithm: str
    level: str
    creator: str
    regression_targets: tuple[str, ...]
    regression_sample_metrics: tuple[str, ...]
    steps: tuple[int, ...]
    time_steps: int
    rolling_origin_stride: int
    prediction_format: str
    skip_predictions_delivery: bool
    features: tuple[str, ...]
    n_samples: int
    seed: int
    min_positive_rows: int
    early_stopping_months: int
    classifier: ClassifierParams
    head: HeadParams

    @classmethod
    def from_mapping(cls, config: Mapping[str, Any]) -> DhurbConfig:
        if not isinstance(config, Mapping):
            _fail(f"Dhurb configuration must be a dict, got {type(config).__name__}.")

        level = _require(config, "level")
        if level not in LEVELS:
            _fail(
                f"Dhurb configuration: 'level' must be one of {list(LEVELS)}, got {level!r}. "
                "Admin-1 needs a spatial level in views-frames first (spec §1.2)."
            )

        time_steps = _positive_int(config, "time_steps")
        steps = _require(config, "steps")
        if (
            not isinstance(steps, (list, tuple))
            or not all(_is_int(s) for s in steps)
            or list(steps) != list(range(1, time_steps + 1))
        ):
            _fail(
                f"Dhurb configuration: 'steps' must be [1, 2, ..., time_steps] with "
                f"time_steps={time_steps}, got {steps!r}."
            )

        skip = _require(config, "skip_predictions_delivery")
        if not isinstance(skip, bool):
            _fail(
                "Dhurb configuration: 'skip_predictions_delivery' must be a bool, "
                f"got {skip!r}."
            )

        seed = _require(config, "seed")
        if not _is_int(seed) or seed < 0:
            _fail(f"Dhurb configuration: 'seed' must be a non-negative int, got {seed!r}.")

        result = cls(
            name=_string(config, "name"),
            algorithm=_exact(config, "algorithm", ALGORITHM),
            level=level,
            creator=_string(config, "creator"),
            regression_targets=_string_list(config, "regression_targets"),
            regression_sample_metrics=_string_list(config, "regression_sample_metrics"),
            steps=tuple(steps),
            time_steps=time_steps,
            rolling_origin_stride=_exact(config, "rolling_origin_stride", ROLLING_ORIGIN_STRIDE),
            prediction_format=_exact(config, "prediction_format", PREDICTION_FORMAT),
            skip_predictions_delivery=skip,
            features=_string_list(config, "features"),
            n_samples=_positive_int(config, "n_samples"),
            seed=seed,
            min_positive_rows=_positive_int(config, "min_positive_rows"),
            early_stopping_months=_positive_int(config, "early_stopping_months"),
            classifier=ClassifierParams.from_mapping(config),
            head=HeadParams.from_mapping(config),
        )
        logger.info(
            "Dhurb configuration '%s': level=%s, targets=%s, features=%s, steps=1..%d, "
            "n_samples=%d, seed=%d",
            result.name,
            result.level,
            list(result.regression_targets),
            list(result.features),
            result.time_steps,
            result.n_samples,
            result.seed,
        )
        return result

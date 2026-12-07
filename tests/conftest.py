"""Shared fixtures: a valid small configuration and a synthetic conflict panel."""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd
import pytest

TARGETS = ["lr_sb_best", "lr_ns_best", "lr_os_best"]


def make_config(**overrides) -> dict:
    """A valid configuration, small enough for fast tests. Overrides replace top-level keys."""
    config = {
        "name": "test_dhurb",
        "algorithm": "DhurbModel",
        "level": "cm",
        "creator": "tests",
        "regression_targets": list(TARGETS),
        "regression_sample_metrics": ["CRPS", "QS_sample", "MCR_sample", "Brier_rgs_sample"],
        "steps": [1, 2, 3],
        "time_steps": 3,
        "rolling_origin_stride": 1,
        "prediction_format": "prediction_frame",
        "skip_predictions_delivery": True,
        "features": list(TARGETS),
        "n_samples": 16,
        "seed": 7,
        "min_positive_rows": 5,
        "early_stopping_months": 12,
        "classifier": {
            "max_depth": 3,
            "learning_rate": 0.3,
            "subsample": 0.8,
            "max_estimators": 30,
            "early_stopping_rounds": 5,
            "n_jobs": 1,
            "eval_metric": "logloss",
            "scale_pos_weight": 1,
        },
        "head": {
            "learning_rate": 0.1,
            "max_stages": 30,
            "base_max_depth": 3,
            "early_stopping_rounds": 5,
            "score": "CRPScore",
        },
    }
    config.update(copy.deepcopy(overrides))
    return config


def make_panel(
    n_units: int = 20,
    first_month: int = 100,
    n_months: int = 96,
    targets: list[str] = TARGETS,
    seed: int = 0,
) -> pd.DataFrame:
    """A (month_id, country_id) panel of persistent, zero-inflated counts per target.

    Each unit's conflict state follows a two-state Markov chain (onset 5%, persistence 85%),
    so a target's own history predicts it, as the version 1 features assume (R-33).
    """
    rng = np.random.default_rng(seed)
    months = np.arange(first_month, first_month + n_months)
    units = np.arange(1, n_units + 1) * 10
    data = {}
    for target in targets:
        state = np.zeros((n_months, n_units), dtype=bool)
        state[0] = rng.random(n_units) < 0.3
        for t in range(1, n_months):
            p_on = np.where(state[t - 1], 0.85, 0.05)
            state[t] = rng.random(n_units) < p_on
        size = np.maximum(1, np.rint(rng.lognormal(1.5, 1.0, (n_months, n_units))))
        data[target] = np.where(state, size, 0.0).ravel()
    index = pd.MultiIndex.from_product([months, units], names=["month_id", "country_id"])
    return pd.DataFrame(data, index=index)


@pytest.fixture
def config() -> dict:
    return make_config()


@pytest.fixture
def panel() -> pd.DataFrame:
    return make_panel()

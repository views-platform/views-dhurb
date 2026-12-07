"""DhurbModel: all hurdle models M(k, s) for one run (spec §4, §6, §7.2)."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from importlib.metadata import PackageNotFoundError, version
from typing import Any

import numpy as np
import pandas as pd
from views_frames import PredictionFrame

from views_dhurb.model.dhurb_config import DhurbConfig
from views_dhurb.model.frame_boundary import FrameBoundary
from views_dhurb.model.hurdle_model import HurdleModel
from views_dhurb.model.sampler import Purpose, draw_samples, int_seed, seed_sequence

logger = logging.getLogger(__name__)

# The declarations a fitted model must share with the run that loads it (R-25).
ARTIFACT_KEYS = ("regression_targets", "steps", "level", "features", "n_samples")


class StaleArtifactError(ValueError):
    """A fitted model does not match the run that tries to use it (R-25)."""


def package_version() -> str:
    """The installed views-dhurb version, recorded in every fitted model (R-25)."""
    try:
        return version("views-dhurb")
    except PackageNotFoundError:  # pragma: no cover - only when run from a bare checkout
        return "unknown"


class DhurbModel:
    """A direct multi-step, multi-target hurdle model, pooled over all units.

    Purpose:
        The model layer's entry point (R-22). For each declared target k and step s it fits
        one ``HurdleModel`` on all units together (R-18, R-19, R-20), and at a forecast
        origin turns their parameters into S draws per unit, step and target.

    Non-goals:
        Knows nothing of views-pipeline-core, artifacts, run types or partitions (R-21):
        the caller passes the training panel to ``fit`` and the panel holding the origin's
        features to ``predict``. Predictions are never fed back as inputs (R-18).

    Assumptions:
        The panel follows the data contract (R-04): a (month, unit) index and the declared
        target and feature columns, all from the data factory (R-32).

    Guarantees:
        - The configuration is validated on construction (R-26).
        - ``fit`` validates the panel (R-05) before any fitting, and fits on all of it: the
          last training month T is the panel's last month.
        - ``predict`` returns ``{target: PredictionFrame}`` with keys equal to
          ``regression_targets``; each frame has N = (units at the origin) × (steps) rows,
          time = origin + s, and ``y_pred`` of shape (N, n_samples), float32.
        - Same data, configuration and seed give byte-identical draws (R-15). The draws of
          one (target, step) do not depend on which other targets are declared.

    Failure:
        ``ConfigError``, ``InputDataError`` or ``HurdleTrainingError``, each logged at ERROR
        with the reason; ``RuntimeError`` if ``predict`` is called before ``fit``.

    Caller note:
        Every unit-month row of the panel is used, so slicing the panel to the training
        partition is the caller's job. Draws are independent across units, targets and
        steps (R-16).
    """

    def __init__(self, config: Mapping[str, Any]) -> None:
        self.config = DhurbConfig.from_mapping(config)
        self.boundary = FrameBoundary(self.config.level, self.config.features)
        self.models_: dict[tuple[str, int], HurdleModel] = {}
        self.training_window_: tuple[int, int] | None = None
        self.package_version_: str | None = None

    def fit(self, df: pd.DataFrame) -> DhurbModel:
        cfg = self.config
        self.boundary.validate(df, cfg.regression_targets)
        months = df.index.get_level_values(0)
        first_month, last_month = int(months.min()), int(months.max())
        logger.info(
            "Dhurb '%s': fitting %d targets x %d steps on months %d..%d (%d rows)",
            cfg.name,
            len(cfg.regression_targets),
            len(cfg.steps),
            first_month,
            last_month,
            len(df),
        )
        models: dict[tuple[str, int], HurdleModel] = {}
        for target in cfg.regression_targets:
            for step in cfg.steps:
                rows = self.boundary.training_rows(df, target, step)
                logger.info(
                    "Dhurb '%s' %s step %d: %d training rows, %d dropped (no row at t + %d)",
                    cfg.name,
                    target,
                    step,
                    rows.y.shape[0],
                    rows.n_dropped,
                    step,
                )
                model = HurdleModel(
                    name=f"{target} step {step}",
                    classifier=cfg.classifier,
                    head=cfg.head,
                    min_positive_rows=cfg.min_positive_rows,
                    classifier_seed=int_seed(
                        seed_sequence(cfg.seed, target, step, Purpose.CLASSIFIER)
                    ),
                    head_seed=int_seed(seed_sequence(cfg.seed, target, step, Purpose.HEAD)),
                )
                model.fit(
                    rows.x,
                    rows.y,
                    unit=rows.unit,
                    target_month=rows.target_month,
                    last_month=last_month,
                    holdout_months=cfg.early_stopping_months,
                    step=step,
                )
                models[(target, step)] = model
        self.models_ = models
        self.training_window_ = (first_month, last_month)
        self.package_version_ = package_version()
        logger.info("Dhurb '%s': fitted %d hurdle models", cfg.name, len(models))
        return self

    def assert_matches(self, config: Mapping[str, Any]) -> None:
        """Refuse to serve a run whose declarations differ from this model's (R-25).

        Validates ``config`` with the configuration contract, then compares targets,
        steps, level, features and ``n_samples``. Raises ``StaleArtifactError`` naming
        every key that differs, with both values, after logging it at ERROR.
        """
        run = DhurbConfig.from_mapping(config)
        differences = [
            f"{key}: artifact {getattr(self.config, key)!r}, run {getattr(run, key)!r}"
            for key in ARTIFACT_KEYS
            if getattr(self.config, key) != getattr(run, key)
        ]
        if differences:
            message = (
                f"Dhurb artifact '{self.config.name}' (trained on months "
                f"{self.training_window_}, package {self.package_version_}) does not match "
                f"the run's configuration: " + "; ".join(differences) + ". Retrain."
            )
            logger.error(message)
            raise StaleArtifactError(message)

    def predict(self, df: pd.DataFrame, origin_month: int) -> dict[str, PredictionFrame]:
        cfg = self.config
        if not self.models_:
            message = f"Dhurb '{cfg.name}': predict called before fit."
            logger.error(message)
            raise RuntimeError(message)
        self.boundary.validate(df, targets=())
        x, unit = self.boundary.origin_rows(df, origin_month)
        frames: dict[str, PredictionFrame] = {}
        for target in cfg.regression_targets:
            draws_by_step = []
            for step in cfg.steps:
                p, mu, sigma = self.models_[(target, step)].predict_params(x)
                rng = np.random.default_rng(
                    seed_sequence(cfg.seed, target, step, Purpose.SAMPLER, origin_month)
                )
                draws_by_step.append(draw_samples(p, mu, sigma, cfg.n_samples, rng))
            frames[target] = self.boundary.prediction_frame(
                draws_by_step, cfg.steps, unit, origin_month
            )
        logger.info(
            "Dhurb '%s': predicted origin %d for %d units, %d steps, %d targets",
            cfg.name,
            origin_month,
            unit.shape[0],
            len(cfg.steps),
            len(frames),
        )
        return frames

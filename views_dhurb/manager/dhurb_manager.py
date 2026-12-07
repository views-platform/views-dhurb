"""DhurbManager: the single views-pipeline-core adapter (spec §7.5, R-24; ADR-001 category 6)."""

from __future__ import annotations

import logging
import pickle
from pathlib import Path

import pandas as pd
from views_frames import PredictionFrame
from views_pipeline_core.files.utils import generate_model_file_name, read_dataframe
from views_pipeline_core.managers.model import ForecastingModelManager, ModelPathManager

from views_dhurb.model import DhurbModel, StaleArtifactError
from views_dhurb.model.dhurb_model import package_version

logger = logging.getLogger(__name__)

ARTIFACT_EXTENSION = ".pkl"


class DhurbManager(ForecastingModelManager):
    """Routes the pipeline's train, evaluate and forecast calls to ``DhurbModel``.

    Purpose:
        The only module that imports views-pipeline-core (R-21). It reads the cached input
        and the partition bounds from the pipeline, calls the model layer, and saves and
        loads artifacts under the platform's naming template (R-25).

    Non-goals:
        No model logic, sampling or target-specific rules (ADR-001). No streaming
        evaluation override yet (spec §7.5: not required in version 1).

    Assumptions:
        The pipeline has fetched data before any stage runs, so ``_get_cached_data_path()``
        and ``self._data_loader.partition_dict`` are set. The cached panel covers the
        training months and, for calibration and validation, the test window.

    Guarantees:
        - Training fits on the partition's training months only, and saves one artifact:
          the pickled ``DhurbModel``, holding every M(k, s), the configuration, the
          training window and the package version.
        - Evaluation and sweep return ``{target: [PredictionFrame] * n_origins}``; origin i
          is ``test_start - 1 + i``, the same anchor the pipeline uses to map steps.
        - Forecasting returns ``{target: PredictionFrame}`` from origin
          ``self._data_loader.month_last``.
        - A loaded artifact is checked against the run's configuration before use, and
          refused if targets, steps, level, features or ``n_samples`` differ, if its file
          is for another run type, or if its training window does not end at this run's
          training-partition end. A different package version is logged at WARNING.

    Failure:
        Errors from the model layer propagate unchanged (they are already logged).
        ``TypeError`` if an artifact file does not hold a ``DhurbModel``.
    """

    def __init__(
        self,
        model_path: ModelPathManager,
        wandb_notifications: bool = False,
        use_prediction_store: bool = False,
    ) -> None:
        super().__init__(model_path, wandb_notifications, use_prediction_store)
        logger.info("Initialised DhurbManager")

    # ---- shared ---------------------------------------------------------------------

    def _load_panel(self) -> pd.DataFrame:
        return read_dataframe(self._get_cached_data_path())

    def _partition(self) -> dict:
        return self._data_loader.partition_dict

    def _load_artifact(self, artifact_name: str | None) -> DhurbModel:
        path: Path = self._model_path.resolve_artifact_path(
            run_type=self.config["run_type"], artifact_name=artifact_name or None
        )
        with open(path, "rb") as f:
            model = pickle.load(f)
        if not isinstance(model, DhurbModel):
            message = f"Artifact {path} holds a {type(model).__name__}, not a DhurbModel."
            logger.error(message)
            raise TypeError(message)
        model.assert_matches(self.config)
        self._assert_artifact_fits_run(model, path)
        # The pipeline reads the artifact's timestamp from the run configuration.
        self._config_manager.add_config({"timestamp": path.stem[-15:]})
        logger.info("Loaded Dhurb artifact %s", path.name)
        return model

    def _assert_artifact_fits_run(self, model: DhurbModel, path: Path) -> None:
        """R-25: the artifact is for this run type and was trained on this partition."""
        run_type = self.config["run_type"]
        problems = []
        if not path.name.startswith(f"{run_type}_model"):
            problems.append(f"its file name {path.name!r} is not for run type {run_type!r}")
        first, last = (int(m) for m in self._partition()["train"])
        window = model.training_window_
        if window is None or window[1] != last or window[0] < first:
            problems.append(
                f"it was trained on months {window}, but this run's training partition "
                f"is {first}..{last}"
            )
        if problems:
            message = f"Dhurb artifact {path.name} cannot serve this run: " + "; ".join(
                problems
            ) + ". Retrain."
            logger.error(message)
            raise StaleArtifactError(message)
        installed = package_version()
        if model.package_version_ != installed:
            logger.warning(
                "Dhurb artifact %s was trained with views-dhurb %s; %s is installed. "
                "Check the release notes for changes to fitted models.",
                path.name,
                model.package_version_,
                installed,
            )

    def _predict_origins(
        self, model: DhurbModel, eval_type: str
    ) -> dict[str, list[PredictionFrame]]:
        panel = self._load_panel()
        base_origin = int(self._partition()["test"][0]) - 1
        n_origins = self._resolve_evaluation_sequence_number(eval_type)
        predictions: dict[str, list[PredictionFrame]] = {}
        for i in range(n_origins):
            for target, frame in model.predict(panel, base_origin + i).items():
                predictions.setdefault(target, []).append(frame)
        return predictions

    # ---- ForecastingModelManager ----------------------------------------------------

    def _train_model_artifact(self) -> DhurbModel:
        first, last = (int(m) for m in self._partition()["train"])
        panel = self._load_panel()
        months = panel.index.get_level_values(0)
        train = panel[(months >= first) & (months <= last)]
        logger.info("Dhurb training on months %d..%d (%d rows)", first, last, len(train))
        model = DhurbModel(self.config).fit(train)

        filename = generate_model_file_name(self.config["run_type"], ARTIFACT_EXTENSION)
        path = self._model_path.artifacts / filename
        with open(path, "wb") as f:
            pickle.dump(model, f)
        logger.info("Saved Dhurb artifact %s", filename)
        return model

    def _evaluate_model_artifact(
        self, eval_type: str, artifact_name: str
    ) -> dict[str, list[PredictionFrame]]:
        model = self._load_artifact(artifact_name)
        return self._predict_origins(model, eval_type)

    def _forecast_model_artifact(self, artifact_name: str) -> dict[str, PredictionFrame]:
        model = self._load_artifact(artifact_name)
        origin = int(self._data_loader.month_last)
        return model.predict(self._load_panel(), origin)

    def _evaluate_sweep(
        self, eval_type: str, model: DhurbModel
    ) -> dict[str, list[PredictionFrame]]:
        return self._predict_origins(model, eval_type)

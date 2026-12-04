"""Pipeline adapter tests: end to end through DhurbManager with a minimal fake pipeline
(spec R-23, R-24, R-25, R-30 and the §9 end-to-end and stale-artifact tests)."""

from __future__ import annotations

import pickle
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from conftest import TARGETS, make_config, make_panel
from views_frames import PredictionFrame

from views_dhurb.manager.dhurb_manager import DhurbManager
from views_dhurb.model import DhurbModel, StaleArtifactError

TRAIN = (100, 180)
TEST = (181, 195)  # time_steps (3) + 12 shifts = 15 months, as the pipeline enforces


class FakeConfigManager:
    def __init__(self, config: dict) -> None:
        self.config = dict(config)

    def get_combined_config(self) -> dict:
        return dict(self.config)  # a fresh dict on each access, like pipeline-core

    def add_config(self, values: dict) -> None:
        self.config.update(values)


class FakeModelPath:
    def __init__(self, artifacts: Path) -> None:
        self.artifacts = artifacts

    def resolve_artifact_path(self, run_type: str, artifact_name: str | None = None) -> Path:
        if artifact_name:
            return self.artifacts / artifact_name
        files = sorted(self.artifacts.glob(f"{run_type}_model_*"), reverse=True)
        if not files:
            raise FileNotFoundError(run_type)
        return files[0]


def make_manager(tmp_path: Path, config: dict, run_type: str = "calibration") -> DhurbManager:
    """A DhurbManager wired to fakes of the few pipeline attributes it uses."""
    panel = make_panel(first_month=100, n_months=96)
    data_path = tmp_path / "data.parquet"
    if not data_path.exists():
        panel.to_parquet(data_path)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir(exist_ok=True)
    manager = DhurbManager.__new__(DhurbManager)  # skip the pipeline's own set-up
    manager._sweep = False
    manager._config_manager = FakeConfigManager({**config, "run_type": run_type})
    manager._model_path = FakeModelPath(artifacts)
    manager._cached_data_path = data_path
    manager._data_loader = SimpleNamespace(
        partition_dict={"train": TRAIN, "test": TEST}, month_last=TEST[1]
    )
    return manager


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("dhurb")
    manager = make_manager(tmp_path, make_config())
    model = manager._train_model_artifact()
    return tmp_path, manager, model


# 🟩 green -------------------------------------------------------------------------------


def test_train_fits_on_training_months_only_and_saves_one_artifact(trained):
    tmp_path, manager, model = trained
    assert model.training_window_ == TRAIN  # no test-window month is a training row (R-30)
    files = list((tmp_path / "artifacts").glob("calibration_model_*.pkl"))
    assert len(files) == 1
    with open(files[0], "rb") as f:
        stored = pickle.load(f)
    assert isinstance(stored, DhurbModel)
    assert stored.training_window_ == TRAIN
    assert stored.package_version_
    assert set(stored.models_) == {(t, s) for t in TARGETS for s in (1, 2, 3)}


def test_evaluate_returns_13_origins_per_target_anchored_at_test_start(trained):
    _, manager, _ = trained
    predictions = manager._evaluate_model_artifact("standard", "")
    assert list(predictions) == TARGETS
    base_origin = TEST[0] - 1
    for frames in predictions.values():
        assert len(frames) == 13
        for i, frame in enumerate(frames):
            assert isinstance(frame, PredictionFrame)
            months = sorted(set(frame.identifiers["time"].tolist()))
            assert months == [base_origin + i + s for s in (1, 2, 3)]
    last_month = max(int(f.identifiers["time"].max()) for f in predictions["lr_sb_best"])
    assert last_month == TEST[1]
    assert "timestamp" in manager._config_manager.config


def test_evaluate_by_artifact_name(trained):
    tmp_path, manager, _ = trained
    name = next((tmp_path / "artifacts").glob("calibration_model_*.pkl")).name
    assert len(manager._evaluate_model_artifact("standard", name)["lr_ns_best"]) == 13


def test_forecast_returns_one_frame_per_target_from_the_last_month(trained):
    _, manager, _ = trained
    forecasts = manager._forecast_model_artifact("")
    assert list(forecasts) == TARGETS
    for frame in forecasts.values():
        assert sorted(set(frame.identifiers["time"].tolist())) == [196, 197, 198]


def test_sweep_uses_the_in_memory_model(trained):
    _, manager, model = trained
    a = manager._evaluate_sweep("standard", model)
    b = manager._evaluate_model_artifact("standard", "")
    for target in TARGETS:
        for left, right in zip(a[target], b[target]):
            assert left.values.tobytes() == right.values.tobytes()


# 🟥 red ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "override",
    [
        {"n_samples": 32},
        {"features": ["lr_sb_best"]},
        {"regression_targets": ["lr_sb_best", "lr_ns_best"]},
        {"steps": [1, 2], "time_steps": 2},
        {"level": "pgm"},
    ],
)
def test_stale_artifact_is_refused(trained, override):
    """R-25: an artifact whose declarations differ from the run's is never used."""
    tmp_path, _, _ = trained
    manager = make_manager(tmp_path, make_config(**override))
    with pytest.raises(StaleArtifactError, match=next(iter(override))):
        manager._evaluate_model_artifact("standard", "")
    with pytest.raises(StaleArtifactError):
        manager._forecast_model_artifact("")


def test_artifact_holding_something_else_is_refused(tmp_path):
    manager = make_manager(tmp_path, make_config())
    path = tmp_path / "artifacts" / "calibration_model_20260101_000000.pkl"
    with open(path, "wb") as f:
        pickle.dump({"not": "a model"}, f)
    with pytest.raises(TypeError, match="not a DhurbModel"):
        manager._evaluate_model_artifact("standard", path.name)


def test_evaluation_draws_are_reproducible_across_loads(trained):
    _, manager, _ = trained
    a = manager._evaluate_model_artifact("standard", "")["lr_os_best"]
    b = manager._evaluate_model_artifact("standard", "")["lr_os_best"]
    assert all(np.array_equal(x.values, y.values) for x, y in zip(a, b))


def test_artifact_for_another_run_type_is_refused(trained):
    """R-25 (#8): a validation run must not silently use a calibration artifact."""
    tmp_path, _, _ = trained
    name = next((tmp_path / "artifacts").glob("calibration_model_*.pkl")).name
    manager = make_manager(tmp_path, make_config(), run_type="validation")
    with pytest.raises(StaleArtifactError, match="not for run type 'validation'"):
        manager._evaluate_model_artifact("standard", name)


def test_artifact_from_another_training_window_is_refused(trained):
    """R-25 (#8): a bumped partition invalidates the artifact."""
    tmp_path, _, _ = trained
    manager = make_manager(tmp_path, make_config())
    manager._data_loader.partition_dict = {"train": (100, 179), "test": (180, 194)}
    with pytest.raises(StaleArtifactError, match="trained on months"):
        manager._evaluate_model_artifact("standard", "")


def test_other_package_version_is_logged_not_refused(trained, caplog, monkeypatch):
    _, manager, _ = trained
    import views_dhurb.manager.dhurb_manager as manager_module

    monkeypatch.setattr(manager_module, "package_version", lambda: "999.0.0")
    with caplog.at_level("WARNING", logger="views_dhurb.manager.dhurb_manager"):
        manager._forecast_model_artifact("")
    assert "999.0.0 is installed" in caplog.text

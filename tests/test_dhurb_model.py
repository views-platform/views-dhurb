"""DhurbModel tests (spec R-15, R-18 to R-23, and the §9 contract and reproducibility tests)."""

from __future__ import annotations

import ast
from pathlib import Path

import numpy as np
import pytest
from conftest import TARGETS, make_config, make_panel
from views_frames import PredictionFrame, SpatialLevel

from views_dhurb.model import ConfigError, DhurbModel, InputDataError

MODEL_DIR = Path(__file__).resolve().parents[1] / "views_dhurb" / "model"


@pytest.fixture(scope="module")
def fitted() -> tuple[DhurbModel, object]:
    panel = make_panel()
    model = DhurbModel(make_config()).fit(panel)
    return model, panel


# 🟩 green -------------------------------------------------------------------------------


def test_predict_returns_one_frame_per_target_with_the_contracted_shape(fitted):
    model, panel = fitted
    origin = int(panel.index.get_level_values(0).max())
    frames = model.predict(panel, origin)
    assert list(frames) == TARGETS
    n_units = panel.index.get_level_values(1).nunique()
    for frame in frames.values():
        assert isinstance(frame, PredictionFrame)
        assert frame.values.shape == (n_units * 3, 16)
        assert frame.values.dtype == np.float32
        assert frame.index.level is SpatialLevel.CM
        times = sorted(set(frame.identifiers["time"].tolist()))
        assert times == [origin + 1, origin + 2, origin + 3]
        values = frame.values
        assert np.isfinite(values).all() and (values >= 0).all()
        assert np.array_equal(values, np.rint(values))


def test_fit_covers_every_target_and_step(fitted):
    model, panel = fitted
    assert set(model.models_) == {(t, s) for t in TARGETS for s in (1, 2, 3)}
    months = panel.index.get_level_values(0)
    assert model.training_window_ == (int(months.min()), int(months.max()))


def test_same_data_config_and_seed_give_byte_identical_draws(fitted):
    """R-15 reproducibility, across two independent fits."""
    model, panel = fitted
    origin = int(panel.index.get_level_values(0).max())
    again = DhurbModel(make_config()).fit(panel)
    a, b = model.predict(panel, origin), again.predict(panel, origin)
    for target in TARGETS:
        assert a[target].values.tobytes() == b[target].values.tobytes()


def test_a_different_seed_gives_different_draws(fitted):
    model, panel = fitted
    origin = int(panel.index.get_level_values(0).max())
    other = DhurbModel(make_config(seed=8)).fit(panel)
    a, b = model.predict(panel, origin), other.predict(panel, origin)
    assert any(a[t].values.tobytes() != b[t].values.tobytes() for t in TARGETS)


def test_different_origins_get_independent_draws(fitted):
    """The sampler stream includes the origin month, so two origins with identical
    features do not get identical draws."""
    model, panel = fitted
    origin = int(panel.index.get_level_values(0).max())
    copy = panel.copy()
    later = copy.xs(origin, level=0, drop_level=False).rename(index={origin: origin + 1}, level=0)
    extended = __import__("pandas").concat([copy, later])
    a = model.predict(extended, origin)["lr_sb_best"].values
    b = model.predict(extended, origin + 1)["lr_sb_best"].values
    assert a.tobytes() != b.tobytes()


# 🟫 beige -------------------------------------------------------------------------------


def test_one_unit_and_one_target():
    """§9: a single-unit panel and a single-target configuration work."""
    panel = make_panel(n_units=1, n_months=400, targets=["lr_sb_best"], seed=3)
    config = make_config(
        regression_targets=["lr_sb_best"],
        features=["lr_sb_best"],
        # One unit's chain is persistent, so a holdout can hold few positives by chance.
        # This test is about shapes, not the R-11 guard, which has its own tests.
        early_stopping_months=60,
        min_positive_rows=1,
    )
    model = DhurbModel(config).fit(panel)
    origin = int(panel.index.get_level_values(0).max())
    frames = model.predict(panel, origin)
    assert list(frames) == ["lr_sb_best"]
    assert frames["lr_sb_best"].values.shape == (3, 16)


def test_draws_of_a_target_do_not_depend_on_the_other_targets(fitted):
    """Seed streams are keyed by target name, so adding or reordering targets does not
    change a target's draws."""
    model, panel = fitted
    origin = int(panel.index.get_level_values(0).max())
    reordered = make_config(regression_targets=list(reversed(TARGETS)))
    other = DhurbModel(reordered).fit(panel)
    a, b = model.predict(panel, origin), other.predict(panel, origin)
    for target in TARGETS:
        assert a[target].values.tobytes() == b[target].values.tobytes()


def test_predict_before_fit_raises():
    with pytest.raises(RuntimeError, match="before fit"):
        DhurbModel(make_config()).predict(make_panel(), 150)


def test_invalid_configuration_raises_on_construction():
    with pytest.raises(ConfigError):
        DhurbModel(make_config(n_samples=0))


# 🟥 red ---------------------------------------------------------------------------------


def test_bad_input_is_refused_before_any_fitting():
    panel = make_panel()
    panel.iloc[5, 0] = np.nan
    model = DhurbModel(make_config())
    with pytest.raises(InputDataError, match="missing or infinite"):
        model.fit(panel)
    assert model.models_ == {}


def test_model_layer_never_imports_views_pipeline_core():
    """R-21: no module under views_dhurb/model/ imports views_pipeline_core."""
    offenders = []
    for path in MODEL_DIR.rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            if any(n.split(".")[0] == "views_pipeline_core" for n in names):
                offenders.append(path.name)
    assert offenders == []
    assert any(MODEL_DIR.rglob("*.py"))

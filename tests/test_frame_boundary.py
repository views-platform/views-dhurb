"""Frame boundary tests (spec R-04, R-05, R-07, R-08, R-23)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import TARGETS, make_panel
from views_frames import PredictionFrame, SpatialLevel

from views_dhurb.model.frame_boundary import FrameBoundary, InputDataError


@pytest.fixture
def boundary() -> FrameBoundary:
    return FrameBoundary("cm", TARGETS)


# 🟩 green -------------------------------------------------------------------------------


def test_valid_panel_passes(boundary, panel):
    boundary.validate(panel, TARGETS)


@pytest.mark.parametrize("step", [1, 2, 7])
def test_training_rows_pair_features_at_t_with_target_at_t_plus_s(boundary, step):
    """R-07, R-08: every pair is (features at t, target at t + s) for the same unit."""
    df = make_panel(n_units=4, n_months=20)
    rows = boundary.training_rows(df, "lr_ns_best", step)
    for i in range(rows.y.shape[0]):
        t, u = rows.feature_month[i], rows.unit[i]
        assert rows.target_month[i] == t + step
        assert np.array_equal(rows.x[i], df.loc[(t, u), list(TARGETS)].to_numpy(dtype=float))
        assert rows.y[i] == df.loc[(t + step, u), "lr_ns_best"]
    # Every (t, u) whose t + s exists is used; the last s months of each unit are dropped.
    assert rows.y.shape[0] == 4 * (20 - step)
    assert rows.n_dropped == 4 * step


def test_prediction_frame_layout(boundary):
    units = np.array([10, 20, 30])
    draws = [np.full((3, 5), float(s), dtype=np.float32) for s in (1, 2)]
    frame = boundary.prediction_frame(draws, (1, 2), units, origin_month=500)
    assert isinstance(frame, PredictionFrame)
    assert frame.values.shape == (6, 5)
    assert frame.values.dtype == np.float32
    assert frame.index.level is SpatialLevel.CM
    ids = frame.identifiers
    assert ids["time"].tolist() == [501, 501, 501, 502, 502, 502]
    assert ids["unit"].tolist() == [10, 20, 30, 10, 20, 30]
    assert frame.values[:3].min() == 1 and frame.values[3:].min() == 2


def test_pgm_level_maps_to_pgm(panel):
    frame = FrameBoundary("pgm", TARGETS).prediction_frame(
        [np.zeros((1, 2), dtype=np.float32)], (1,), np.array([5]), 10
    )
    assert frame.index.level is SpatialLevel.PGM


# 🟫 beige -------------------------------------------------------------------------------


def test_unbalanced_panel_drops_only_missing_pairs(boundary):
    """A unit that leaves the panel contributes no pair across the gap; nothing is filled."""
    df = make_panel(n_units=3, n_months=10)
    first_month = df.index.get_level_values(0).min()
    df = df.drop(index=(first_month + 5, 20))
    rows = boundary.training_rows(df, "lr_sb_best", 1)
    pairs = set(zip(rows.feature_month.tolist(), rows.unit.tolist()))
    assert (first_month + 4, 20) not in pairs  # its t + 1 row was removed
    assert (first_month + 5, 20) not in pairs  # the removed row itself
    assert (first_month + 6, 20) in pairs


def test_index_names_are_not_used(boundary, panel):
    """The spatial level comes from the declaration, not the index name (ADR-003)."""
    renamed = panel.rename_axis(["anything", "else"])
    boundary.validate(renamed, TARGETS)
    rows_a = boundary.training_rows(panel, "lr_sb_best", 2)
    rows_b = boundary.training_rows(renamed, "lr_sb_best", 2)
    assert np.array_equal(rows_a.x, rows_b.x) and np.array_equal(rows_a.y, rows_b.y)


def test_origin_rows_returns_units_present_at_origin(boundary):
    df = make_panel(n_units=3, n_months=10)
    origin = int(df.index.get_level_values(0).max())
    df = df.drop(index=(origin, 30))
    x, units = boundary.origin_rows(df, origin)
    assert units.tolist() == [10, 20]
    assert x.shape == (2, len(TARGETS))


def test_origin_without_rows_is_refused(boundary, panel):
    with pytest.raises(InputDataError, match="no rows at the forecast origin month 9999"):
        boundary.origin_rows(panel, 9999)


def test_unknown_level_is_refused():
    with pytest.raises(InputDataError, match="unknown level"):
        FrameBoundary("admin1", TARGETS)


# 🟥 red ---------------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
@pytest.mark.parametrize("column", TARGETS)
def test_non_finite_values_are_refused_naming_column_and_count(boundary, panel, bad, column):
    """R-05: missing or infinite values are refused, never filled."""
    df = panel.copy()
    df.iloc[[3, 8], df.columns.get_loc(column)] = bad
    with pytest.raises(InputDataError, match=f"'{column}' has 2 missing or infinite"):
        boundary.validate(df, TARGETS)


def test_negative_target_is_refused(boundary, panel):
    df = panel.copy()
    df.iloc[0, df.columns.get_loc("lr_os_best")] = -1
    with pytest.raises(InputDataError, match="'lr_os_best' has 1 negative"):
        boundary.validate(df, TARGETS)


def test_fractional_target_is_refused(boundary, panel):
    df = panel.copy()
    df.iloc[0, df.columns.get_loc("lr_sb_best")] = 2.5
    with pytest.raises(InputDataError, match="'lr_sb_best' has 1 values that are not integers"):
        boundary.validate(df, TARGETS)


def test_fractional_feature_is_allowed():
    """Only targets must be integer counts; a non-target feature may be any finite number."""
    df = make_panel(n_units=2, n_months=5)
    df["gdp"] = 0.5
    FrameBoundary("cm", [*TARGETS, "gdp"]).validate(df, TARGETS)


def test_missing_column_is_refused(boundary, panel):
    with pytest.raises(InputDataError, match=r"missing declared columns: \['lr_ns_best'\]"):
        boundary.validate(panel.drop(columns="lr_ns_best"), TARGETS)


def test_non_numeric_column_is_refused(boundary, panel):
    df = panel.copy()
    df["lr_sb_best"] = "x"
    with pytest.raises(InputDataError, match="'lr_sb_best' is not numeric"):
        boundary.validate(df, TARGETS)


def test_duplicate_rows_are_refused(boundary, panel):
    df = pd.concat([panel, panel.iloc[:2]])
    with pytest.raises(InputDataError, match="2 duplicate"):
        boundary.validate(df, TARGETS)


def test_single_level_index_is_refused(boundary, panel):
    with pytest.raises(InputDataError, match="two-level index"):
        boundary.validate(panel.reset_index(level=1), TARGETS)


def test_non_integer_index_is_refused(boundary, panel):
    df = panel.copy()
    df.index = df.index.set_levels(df.index.levels[0].astype(float), level=0)
    with pytest.raises(InputDataError, match="level 0 .month. must be integer"):
        boundary.validate(df, TARGETS)


def test_planted_future_column_is_not_shifted(boundary):
    """R-07 red team: a feature column is always read at t, never at t + s. A column that
    equals the target at t + s is used as given, so the pairing itself adds no lookahead;
    the test plants the target's own value and checks the feature is the value at t."""
    df = make_panel(n_units=3, n_months=12)
    df["sb_copy"] = df["lr_sb_best"]
    b = FrameBoundary("cm", ["sb_copy"])
    rows = b.training_rows(df, "lr_sb_best", 3)
    expected = [df.loc[(t, u), "lr_sb_best"] for t, u in zip(rows.feature_month, rows.unit)]
    assert np.array_equal(rows.x[:, 0], expected)
    assert not np.array_equal(rows.x[:, 0], rows.y)

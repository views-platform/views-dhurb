"""The frame boundary: input panel to arrays, and draws to PredictionFrames (spec §3, §7.3)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from views_frames import PredictionFrame, SpatialLevel, SpatioTemporalIndex

logger = logging.getLogger(__name__)

_LEVELS = {"cm": SpatialLevel.CM, "pgm": SpatialLevel.PGM}


class InputDataError(ValueError):
    """The input panel breaks the data contract (R-04, R-05)."""


def _fail(message: str) -> None:
    logger.error(message)
    raise InputDataError(message)


@dataclass(frozen=True)
class TrainingRows:
    """The (x_t, y_{t+s}) pairs for one target and one step (R-08)."""

    x: NDArray[np.float64]
    y: NDArray[np.float64]
    unit: NDArray[np.int64]
    feature_month: NDArray[np.int64]
    target_month: NDArray[np.int64]
    n_dropped: int


class FrameBoundary:
    """Converts the pipeline's input panel to model arrays, and draws to PredictionFrames.

    Purpose:
        The only place that knows how panel rows map to array rows. It validates the input
        panel (R-04, R-05), pairs features at month t with a target at month t + s (R-07,
        R-08), extracts the feature rows at a forecast origin, and wraps draws as views-frames
        ``PredictionFrame``s (R-23).

    Non-goals:
        No modelling decisions, no filling of missing values, no transformation of values.

    Assumptions:
        The panel is a pandas DataFrame with a two-level index whose first level is the
        month (``month_id``) and second the unit. Levels are read by position, never by
        name: the spatial level comes from the declared ``level`` (ADR-003).

    Guarantees:
        - ``validate`` refuses: a wrong index shape; non-integer or duplicate index rows;
          a missing declared column; a non-finite value in a declared column; a target
          value that is negative or not an integer. Each message names the column and the
          number of bad rows.
        - ``training_rows`` returns, for every unit and month t that has a row at t + s for
          the same unit, the features at t and the target at t + s. Rows without a row at
          t + s are dropped and counted, not filled.
        - ``prediction_frame`` builds one frame whose rows are ordered step-major (all units
          for step 1, then step 2, ...) with time = origin + s.

    Failure:
        Raises ``InputDataError`` (logged at ERROR).
    """

    def __init__(self, level: str, features: Sequence[str]) -> None:
        if level not in _LEVELS:
            _fail(f"Frame boundary: unknown level {level!r}; known: {sorted(_LEVELS)}.")
        self.level = _LEVELS[level]
        self.features = tuple(features)

    # ---- input --------------------------------------------------------------------

    def validate(self, df: pd.DataFrame, targets: Sequence[str]) -> None:
        """Refuse a panel that breaks R-04 or R-05. ``targets`` may be empty."""
        if not isinstance(df, pd.DataFrame):
            _fail(f"Input must be a pandas DataFrame, got {type(df).__name__}.")
        if not isinstance(df.index, pd.MultiIndex) or df.index.nlevels != 2:
            _fail(
                "Input must have a two-level index (month, unit); got "
                f"{df.index.nlevels} level(s)."
            )
        for position, label in ((0, "month"), (1, "unit")):
            values = df.index.get_level_values(position)
            if not pd.api.types.is_integer_dtype(values):
                _fail(
                    f"Input index level {position} ({label}) must be integer, "
                    f"got {values.dtype}."
                )
        duplicated = int(df.index.duplicated().sum())
        if duplicated:
            _fail(f"Input has {duplicated} duplicate (month, unit) rows.")

        columns = list(dict.fromkeys([*self.features, *targets]))
        missing = [c for c in columns if c not in df.columns]
        if missing:
            _fail(f"Input is missing declared columns: {missing}.")
        for column in columns:
            try:
                values = df[column].to_numpy(dtype=np.float64)
            except (TypeError, ValueError):
                _fail(f"Input column '{column}' is not numeric (dtype {df[column].dtype}).")
            n_bad = int((~np.isfinite(values)).sum())
            if n_bad:
                _fail(f"Input column '{column}' has {n_bad} missing or infinite values.")
        for column in targets:
            values = df[column].to_numpy(dtype=np.float64)
            n_neg = int((values < 0).sum())
            if n_neg:
                _fail(f"Target column '{column}' has {n_neg} negative values.")
            n_frac = int((values != np.floor(values)).sum())
            if n_frac:
                _fail(f"Target column '{column}' has {n_frac} values that are not integers.")

    def training_rows(self, df: pd.DataFrame, target: str, step: int) -> TrainingRows:
        """Pair features at month t with ``target`` at month t + ``step`` (R-08)."""
        month = df.index.get_level_values(0).to_numpy(dtype=np.int64)
        unit = df.index.get_level_values(1).to_numpy(dtype=np.int64)
        # The target at (t + s, u), re-keyed to (t, u), then aligned to the panel's rows.
        shifted = pd.Series(
            df[target].to_numpy(dtype=np.float64),
            index=pd.MultiIndex.from_arrays([month - step, unit]),
        )
        y_ahead = shifted.reindex(pd.MultiIndex.from_arrays([month, unit])).to_numpy()
        keep = ~np.isnan(y_ahead)
        n_dropped = int((~keep).sum())
        return TrainingRows(
            x=df.loc[:, list(self.features)].to_numpy(dtype=np.float64)[keep],
            y=y_ahead[keep],
            unit=unit[keep],
            feature_month=month[keep],
            target_month=month[keep] + step,
            n_dropped=n_dropped,
        )

    def origin_rows(
        self, df: pd.DataFrame, origin_month: int
    ) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
        """Return the features and unit ids of every unit present at ``origin_month``."""
        month = df.index.get_level_values(0).to_numpy(dtype=np.int64)
        at_origin = month == origin_month
        if not at_origin.any():
            _fail(f"Input has no rows at the forecast origin month {origin_month}.")
        x = df.loc[:, list(self.features)].to_numpy(dtype=np.float64)[at_origin]
        unit = df.index.get_level_values(1).to_numpy(dtype=np.int64)[at_origin]
        return x, unit

    # ---- output -------------------------------------------------------------------

    def prediction_frame(
        self,
        draws_by_step: Sequence[NDArray[np.float32]],
        steps: Sequence[int],
        unit: NDArray[np.int64],
        origin_month: int,
    ) -> PredictionFrame:
        """Stack per-step draws (each N × S) into one PredictionFrame, step-major."""
        if len(draws_by_step) != len(steps):
            _fail(f"Got draws for {len(draws_by_step)} steps but {len(steps)} steps declared.")
        n_units = unit.shape[0]
        for step, draws in zip(steps, draws_by_step):
            if draws.ndim != 2 or draws.shape[0] != n_units:
                _fail(f"Draws for step {step} have shape {draws.shape}; expected ({n_units}, S).")
        y_pred = np.concatenate(draws_by_step, axis=0).astype(np.float32, copy=False)
        time = np.repeat(np.asarray(steps, dtype=np.int64) + origin_month, n_units)
        units = np.tile(unit.astype(np.int64), len(steps))
        index = SpatioTemporalIndex(time=time, unit=units, level=self.level)
        return PredictionFrame(y_pred, index)

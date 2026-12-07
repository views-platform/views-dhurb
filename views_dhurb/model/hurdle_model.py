"""One hurdle model M(k, s): occurrence classifier plus lognormal intensity head (spec §4)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
from ngboost import NGBRegressor
from ngboost.distns import LogNormal
from ngboost.scores import CRPScore
from numpy.typing import NDArray
from sklearn.tree import DecisionTreeRegressor
from xgboost import XGBClassifier

from views_dhurb.model.dhurb_config import ClassifierParams, HeadParams

logger = logging.getLogger(__name__)


class HurdleTrainingError(ValueError):
    """A hurdle model cannot be trained on the rows it was given."""


@dataclass(frozen=True)
class FitDiagnostics:
    """What one fit used and chose; logged, and kept on the fitted model."""

    n_rows: int
    n_positive: int
    n_positive_units: int
    n_holdout_positive: int
    n_trees: int
    n_stages: int


class HurdleModel:
    """The hurdle model for one target k and one forecast step s.

    Purpose:
        Fits the two parts of M(k, s) and returns their parameters for new rows:
        p = P(y > 0 | x) from an XGBoost classifier on all rows (R-09), and (μ, σ) of a
        lognormal for y | y > 0 from an NGBoost head fitted by CRPS on positive rows only
        (R-02). Both μ and σ depend on x.

    Non-goals:
        Does not sample (the sampler does), does not build training rows from a panel (the
        frame boundary does), and does not recalibrate p (R-10). One classifier and one
        head only: no ensemble of copies (R-01).

    Assumptions:
        ``x`` is a finite float matrix; ``y`` holds non-negative integer counts;
        ``target_month`` gives, per row, the month of ``y`` (feature month + step). The
        caller has already validated these (R-05).

    Guarantees:
        - Early stopping uses a time-ordered holdout: rows whose target month is in the
          last ``holdout_months`` months up to ``last_month``. The rows used for fitting
          before early stopping have target month <= last_month - holdout_months - step
          (the gap of R-12), so no fitting target falls after a holdout row's feature
          month.
        - The classifier stops on holdout log loss; the head on holdout CRPS. Each part is
          then refitted on all rows with the chosen number of trees or stages.
        - The same inputs and seeds give the same fitted model.

    Failure:
        Raises ``HurdleTrainingError`` (logged at ERROR), naming the model, when the
        fitting set or the holdout has fewer than ``min_positive_rows`` positive rows
        (R-11), or when the fitting set has no zero rows, so p cannot be learned.

    Caller note:
        ``fit`` logs, per model, the number of positive rows and of distinct units that
        contribute them (R-11). Read p as a raw classifier output: it is checked for
        calibration, not adjusted (R-10).
    """

    def __init__(
        self,
        name: str,
        classifier: ClassifierParams,
        head: HeadParams,
        min_positive_rows: int,
        classifier_seed: int,
        head_seed: int,
    ) -> None:
        self.name = name
        self.classifier_params = classifier
        self.head_params = head
        self.min_positive_rows = min_positive_rows
        self.classifier_seed = classifier_seed
        self.head_seed = head_seed
        self.classifier_: XGBClassifier | None = None
        self.head_: NGBRegressor | None = None
        self.diagnostics_: FitDiagnostics | None = None

    # ---- fitting --------------------------------------------------------------------

    def _fail(self, message: str) -> None:
        message = f"Hurdle model {self.name}: {message}"
        logger.error(message)
        raise HurdleTrainingError(message)

    def _make_classifier(self, n_estimators: int, early_stopping: bool) -> XGBClassifier:
        c = self.classifier_params
        return XGBClassifier(
            objective="binary:logistic",
            eval_metric=c.eval_metric,
            scale_pos_weight=c.scale_pos_weight,
            n_estimators=n_estimators,
            max_depth=c.max_depth,
            learning_rate=c.learning_rate,
            subsample=c.subsample,
            early_stopping_rounds=c.early_stopping_rounds if early_stopping else None,
            tree_method="hist",
            n_jobs=c.n_jobs,
            random_state=self.classifier_seed,
        )

    def _make_head(self, n_estimators: int) -> NGBRegressor:
        h = self.head_params
        return NGBRegressor(
            Dist=LogNormal,
            Score=CRPScore,
            Base=DecisionTreeRegressor(max_depth=h.base_max_depth),
            n_estimators=n_estimators,
            learning_rate=h.learning_rate,
            minibatch_frac=1.0,
            col_sample=1.0,
            random_state=self.head_seed,
            verbose=False,
        )

    def fit(
        self,
        x: NDArray[np.floating],
        y: NDArray[np.floating],
        unit: NDArray[np.integer],
        target_month: NDArray[np.integer],
        last_month: int,
        holdout_months: int,
        step: int,
    ) -> HurdleModel:
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64)
        target_month = np.asarray(target_month)
        positive = y > 0

        holdout = target_month > last_month - holdout_months
        fitting = target_month <= last_month - holdout_months - step

        n_fit_pos = int(positive[fitting].sum())
        n_ho_pos = int(positive[holdout].sum())
        if n_fit_pos < self.min_positive_rows:
            self._fail(
                f"{n_fit_pos} positive rows in the fitting set (target months <= "
                f"{last_month - holdout_months - step}); min_positive_rows is "
                f"{self.min_positive_rows}."
            )
        if n_ho_pos < self.min_positive_rows:
            self._fail(
                f"{n_ho_pos} positive rows in the early-stopping holdout (target months "
                f"{last_month - holdout_months + 1}..{last_month}); min_positive_rows is "
                f"{self.min_positive_rows}."
            )
        if positive[fitting].all():
            self._fail("the fitting set has no zero rows, so P(y > 0) cannot be learned.")

        # Part 1: occurrence classifier. Early stopping on holdout log loss, then refit.
        probe = self._make_classifier(self.classifier_params.max_estimators, True)
        probe.fit(
            x[fitting],
            positive[fitting].astype(np.int8),
            eval_set=[(x[holdout], positive[holdout].astype(np.int8))],
            verbose=False,
        )
        n_trees = int(probe.best_iteration) + 1
        self.classifier_ = self._make_classifier(n_trees, False)
        self.classifier_.fit(x, positive.astype(np.int8), verbose=False)

        # Part 2: intensity head on positives. Early stopping on holdout CRPS, then refit.
        fit_pos = fitting & positive
        ho_pos = holdout & positive
        probe_head = self._make_head(self.head_params.max_stages)
        probe_head.fit(
            x[fit_pos],
            y[fit_pos],
            X_val=x[ho_pos],
            Y_val=y[ho_pos],
            early_stopping_rounds=self.head_params.early_stopping_rounds,
        )
        n_stages = int(probe_head.best_val_loss_itr) + 1
        self.head_ = self._make_head(n_stages)
        self.head_.fit(x[positive], y[positive])

        self.diagnostics_ = FitDiagnostics(
            n_rows=int(y.shape[0]),
            n_positive=int(positive.sum()),
            n_positive_units=int(np.unique(np.asarray(unit)[positive]).size),
            n_holdout_positive=n_ho_pos,
            n_trees=n_trees,
            n_stages=n_stages,
        )
        d = self.diagnostics_
        logger.info(
            "Hurdle model %s: %d rows, %d positive from %d units; holdout positives %d; "
            "classifier %d trees, head %d stages",
            self.name,
            d.n_rows,
            d.n_positive,
            d.n_positive_units,
            d.n_holdout_positive,
            d.n_trees,
            d.n_stages,
        )
        return self

    # ---- prediction -----------------------------------------------------------------

    def predict_params(
        self, x: NDArray[np.floating]
    ) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
        """Return (p, mu, sigma) per row of ``x``. Raises if the model is not fitted."""
        if self.classifier_ is None or self.head_ is None:
            message = f"Hurdle model {self.name}: predict_params called before fit."
            logger.error(message)
            raise RuntimeError(message)
        x = np.asarray(x, dtype=np.float64)
        p = self.classifier_.predict_proba(x)[:, 1].astype(np.float64)
        dist = self.head_.pred_dist(x)
        mu = np.asarray(dist.mu, dtype=np.float64)
        sigma = np.asarray(dist.sigma, dtype=np.float64)
        return p, mu, sigma

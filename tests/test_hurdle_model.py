"""Hurdle model tests (spec R-01, R-02, R-09, R-11, R-12 and the §9 recovery test)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import lognorm

import views_dhurb.model.hurdle_model as hurdle_module
from views_dhurb.model.dhurb_config import ClassifierParams, HeadParams
from views_dhurb.model.hurdle_model import HurdleModel, HurdleTrainingError

CLASSIFIER = ClassifierParams(
    max_depth=3,
    learning_rate=0.05,
    subsample=0.5,
    max_estimators=1000,
    early_stopping_rounds=50,
    n_jobs=4,
    eval_metric="logloss",
    scale_pos_weight=1,
)
HEAD = HeadParams(
    learning_rate=0.05,
    max_stages=1000,
    base_max_depth=3,
    early_stopping_rounds=50,
    score="CRPScore",
)
FAST_CLASSIFIER = ClassifierParams(
    max_depth=2,
    learning_rate=0.3,
    subsample=1.0,
    max_estimators=20,
    early_stopping_rounds=3,
    n_jobs=1,
    eval_metric="logloss",
    scale_pos_weight=1,
)
FAST_HEAD = HeadParams(
    learning_rate=0.1, max_stages=20, base_max_depth=2, early_stopping_rounds=3, score="CRPScore"
)


def _simulate(p, mu, sigma, rng):
    """Integer counts through the R-13 rule: Bernoulli, lognormal, round, floor at 1."""
    occurs = rng.random(p.shape[0]) < p
    z = rng.lognormal(mu, sigma)
    return np.where(occurs, np.maximum(1.0, np.rint(z)), 0.0)


def _p_one_two_three(mu, sigma):
    """P(Y = 1), P(Y = 2), P(Y = 3) given Y > 0, for the issued discrete forecast."""
    cdf = lognorm(s=sigma, scale=np.exp(mu)).cdf
    return np.stack([cdf(1.5), cdf(2.5) - cdf(1.5), cdf(3.5) - cdf(2.5)])


def _lognormal_crps(mu, sigma, y):
    """Closed-form CRPS of LogNormal(mu, sigma) at y > 0, computed independently of ngboost."""
    from scipy.stats import norm

    z = (np.log(y) - mu) / sigma
    return y * (2 * norm.cdf(z) - 1) - 2 * np.exp(mu + sigma**2 / 2) * (
        norm.cdf(z - sigma) + norm.cdf(sigma / np.sqrt(2)) - 1
    )


def _randomised_pit_coverage(mu_fit, sigma_fit, mu_true, sigma_true, rng, n=20_000):
    """Share of fresh positive counts inside the fitted central 80% interval.

    Counts are discrete, so a fixed interval covers more than 80% even under the true
    model. The randomised PIT (Czado et al. 2009) draws u uniformly between the fitted
    distribution function just below and just above the observed count; under the true
    model u is exactly uniform, so the share with 0.1 <= u <= 0.9 is 80% in expectation.
    """
    y = np.maximum(1.0, np.rint(rng.lognormal(mu_true, sigma_true, n)))
    cdf = lognorm(s=sigma_fit, scale=np.exp(mu_fit)).cdf
    lower = np.where(y == 1, 0.0, cdf(y - 0.5))
    upper = cdf(y + 0.5)
    u = lower + (upper - lower) * rng.random(n)
    return float(((u >= 0.1) & (u <= 0.9)).mean())


def _fit_on_regions(p_levels, mu_levels, sigma_levels, seed=1):
    """Fit one HurdleModel on simulated data whose true parameters are piecewise constant.

    x1 in thirds sets p and mu; x2 in halves sets sigma, so the width varies independently
    of the centre and the test checks that the head learns sigma(x) (R-02).
    """

    def truth(x):
        third = np.minimum((x[:, 0] * 3).astype(int), 2)
        half = (x[:, 1] > 0.5).astype(int)
        return p_levels[third], mu_levels[third], sigma_levels[half]

    rng = np.random.default_rng(seed)
    n_months, per_month = 200, 150
    n = n_months * per_month
    x = rng.uniform(0, 1, (n, 2))
    y = _simulate(*truth(x), rng)
    model = HurdleModel("recovery", CLASSIFIER, HEAD, 20, classifier_seed=1, head_seed=2)
    model.fit(
        x,
        y,
        unit=np.zeros(n, dtype=np.int64),
        target_month=np.repeat(np.arange(1, n_months + 1), per_month),
        last_month=n_months,
        holdout_months=24,
        step=1,
    )
    grid = np.array([[a, b] for a in (1 / 6, 1 / 2, 5 / 6) for b in (0.25, 0.75)])
    return model, grid, truth(grid), rng


# 🟩 green -------------------------------------------------------------------------------


def test_recovery_of_known_hurdle_parameters():
    """§9 recovery test, in the region where counts are not dominated by rounding."""
    model, grid, (p_true, mu_true, sigma_true), rng = _fit_on_regions(
        np.array([0.15, 0.5, 0.85]), np.array([1.5, 2.25, 3.0]), np.array([0.4, 0.9])
    )
    p_fit, mu_fit, sigma_fit = model.predict_params(grid)

    assert np.abs(p_fit - p_true).max() <= 0.03
    pk_error = np.abs(_p_one_two_three(mu_fit, sigma_fit) - _p_one_two_three(mu_true, sigma_true))
    assert pk_error.max() <= 0.03
    assert np.abs(np.exp(mu_fit) / np.exp(mu_true) - 1).max() <= 0.10
    for i in range(grid.shape[0]):
        coverage = _randomised_pit_coverage(
            mu_fit[i], sigma_fit[i], mu_true[i], sigma_true[i], rng
        )
        assert abs(coverage - 0.80) <= 0.05, (grid[i], coverage)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Known limitation, tracked in the risk register: the head fits a continuous "
        "lognormal to integer counts by CRPS, so where most positives are 1 or 2 its "
        "sigma is biased and P(Y = 1, 2, 3) is off by up to about 0.14. Accepted (spec OD-6)."
    ),
)
def test_recovery_where_most_positive_counts_are_one_or_two():
    model, grid, (p_true, mu_true, sigma_true), _ = _fit_on_regions(
        np.array([0.15, 0.5, 0.85]), np.array([0.5, 1.5, 3.0]), np.array([0.3, 0.9])
    )
    _, mu_fit, sigma_fit = model.predict_params(grid)
    pk_error = np.abs(_p_one_two_three(mu_fit, sigma_fit) - _p_one_two_three(mu_true, sigma_true))
    assert pk_error.max() <= 0.03


# 🟫 beige -------------------------------------------------------------------------------


def _small_problem(n_months=60, per_month=40, positive_share=0.4, seed=0):
    rng = np.random.default_rng(seed)
    n = n_months * per_month
    x = rng.normal(size=(n, 2))
    y = np.where(rng.random(n) < positive_share, np.maximum(1, np.rint(rng.lognormal(2, 1, n))), 0)
    target_month = np.repeat(np.arange(1, n_months + 1), per_month)
    unit = np.tile(np.arange(per_month), n_months)
    return x, y.astype(float), unit, target_month


def _fit_small(x, y, unit, target_month, min_positive_rows=5, step=1, holdout=12):
    model = HurdleModel("small", FAST_CLASSIFIER, FAST_HEAD, min_positive_rows, 1, 2)
    return model.fit(x, y, unit, target_month, int(target_month.max()), holdout, step)


def test_too_few_positives_in_fitting_set_raises_naming_the_model():
    x, y, unit, month = _small_problem()
    y[month <= 60 - 12 - 1] = 0.0  # no positives outside the holdout
    with pytest.raises(HurdleTrainingError, match="small: 0 positive rows in the fitting set"):
        _fit_small(x, y, unit, month)


def test_too_few_positives_in_holdout_raises():
    x, y, unit, month = _small_problem()
    y[month > 60 - 12] = 0.0
    with pytest.raises(HurdleTrainingError, match="positive rows in the early-stopping holdout"):
        _fit_small(x, y, unit, month)


def test_minimum_is_inclusive():
    """Exactly min_positive_rows positives in each set is enough."""
    x, y, unit, month = _small_problem()
    fitting = month <= 60 - 12 - 1
    holdout = month > 60 - 12
    for part in (fitting, holdout):
        positive_rows = np.flatnonzero(part & (y > 0))
        y[positive_rows[5:]] = 0.0
    _fit_small(x, y, unit, month, min_positive_rows=5)


def test_all_positive_fitting_set_raises():
    x, y, unit, month = _small_problem()
    y[y == 0] = 1.0
    with pytest.raises(HurdleTrainingError, match="no zero rows"):
        _fit_small(x, y, unit, month)


def test_tied_ones_keep_sigma_positive_and_holdout_crps_finite():
    """§9 'tied ones': in one covariate region every positive count is 1 (R-02)."""
    x, y, unit, month = _small_problem(n_months=80, per_month=50)
    region = x[:, 0] > 0.5
    y[region & (y > 0)] = 1.0
    model = HurdleModel("ties", CLASSIFIER, HEAD, 5, 1, 2)
    model.fit(x, y, unit, month, 80, 12, 1)
    _, mu, sigma = model.predict_params(x[region])
    assert np.isfinite(mu).all()
    assert np.isfinite(sigma).all() and (sigma > 0).all()
    holdout_positive = (month > 80 - 12) & (y > 0)
    _, mu_ho, sigma_ho = model.predict_params(x[holdout_positive])
    assert np.isfinite(_lognormal_crps(mu_ho, sigma_ho, y[holdout_positive])).all()


def test_one_classifier_and_one_head():
    """R-01: no ensemble of copies."""
    x, y, unit, month = _small_problem()
    model = _fit_small(x, y, unit, month)
    from ngboost import NGBRegressor
    from xgboost import XGBClassifier

    assert isinstance(model.classifier_, XGBClassifier)
    assert isinstance(model.head_, NGBRegressor)


def test_logs_positive_rows_and_units(caplog):
    """R-11: training logs the positive row count and the number of contributing units."""
    x, y, unit, month = _small_problem()
    with caplog.at_level("INFO", logger="views_dhurb.model.hurdle_model"):
        model = _fit_small(x, y, unit, month)
    d = model.diagnostics_
    assert d.n_positive == int((y > 0).sum())
    assert d.n_positive_units == np.unique(unit[y > 0]).size
    assert f"{d.n_positive} positive from {d.n_positive_units} units" in caplog.text


def test_predict_before_fit_raises():
    model = HurdleModel("unfitted", FAST_CLASSIFIER, FAST_HEAD, 5, 1, 2)
    with pytest.raises(RuntimeError, match="before fit"):
        model.predict_params(np.zeros((1, 2)))


def test_same_seeds_give_the_same_parameters():
    x, y, unit, month = _small_problem()
    a = _fit_small(x, y, unit, month).predict_params(x[:50])
    b = _fit_small(x, y, unit, month).predict_params(x[:50])
    for left, right in zip(a, b):
        assert np.array_equal(left, right)


# 🟥 red ---------------------------------------------------------------------------------


@pytest.mark.parametrize("step", [1, 5, 12])
def test_early_stopping_fitting_rows_respect_the_gap(monkeypatch, step):
    """R-12: no row used for fitting before early stopping has target month > T - H - s,
    and the holdout is exactly the last H target months. Checked on the row sets passed
    to both learners."""
    x, y, unit, month = _small_problem(n_months=80)
    last, holdout_months = 80, 12
    seen = {}

    real_classifier_fit = hurdle_module.XGBClassifier.fit
    real_head_fit = hurdle_module.NGBRegressor.fit

    def classifier_fit(self, X, yy, eval_set=None, **kwargs):
        if eval_set is not None:
            seen["classifier_fit"] = X.copy()
            seen["classifier_holdout"] = eval_set[0][0].copy()
        return real_classifier_fit(self, X, yy, eval_set=eval_set, **kwargs)

    def head_fit(self, X, Y, X_val=None, Y_val=None, **kwargs):
        if X_val is not None:
            seen["head_fit"] = X.copy()
            seen["head_holdout"] = X_val.copy()
        return real_head_fit(self, X, Y, X_val=X_val, Y_val=Y_val, **kwargs)

    monkeypatch.setattr(hurdle_module.XGBClassifier, "fit", classifier_fit)
    monkeypatch.setattr(hurdle_module.NGBRegressor, "fit", head_fit)
    # Put the target month in a feature column so each row's month can be read back.
    x = np.column_stack([x, month.astype(float)])
    _fit_small(x, y, unit, month, step=step, holdout=holdout_months)

    gap_end = last - holdout_months - step
    for key in ("classifier_fit", "head_fit"):
        assert seen[key][:, -1].max() <= gap_end
    assert seen["classifier_fit"][:, -1].max() == gap_end
    for key in ("classifier_holdout", "head_holdout"):
        assert seen[key][:, -1].min() == last - holdout_months + 1
        assert seen[key][:, -1].max() == last


def test_library_early_stopping_has_no_hidden_split_and_no_off_by_one():
    """Pins library behaviour (#23). ngboost makes a random validation split of the
    training rows when early stopping is set on the constructor and no validation set is
    passed; Dhurb must never take that path (R-12). And the number of trees or stages
    kept must be the best iteration + 1, so the refit model equals the probe truncated
    at its best iteration, not one before or after it."""
    x, y, unit, month = _small_problem(n_months=80)
    model = HurdleModel("pin", FAST_CLASSIFIER, FAST_HEAD, 5, 1, 2)

    head = model._make_head(10)
    assert head.early_stopping_rounds is None  # constructor setting that triggers the split
    classifier = model._make_classifier(10, early_stopping=False)
    assert classifier.get_params()["early_stopping_rounds"] is None

    fitting = month <= 80 - 12 - 1
    holdout = month > 80 - 12
    pos_fit, pos_ho = fitting & (y > 0), holdout & (y > 0)
    probe = model._make_head(40)
    probe.fit(x[pos_fit], y[pos_fit], X_val=x[pos_ho], Y_val=y[pos_ho], early_stopping_rounds=3)
    best = probe.best_val_loss_itr
    refit = model._make_head(best + 1).fit(x[pos_fit], y[pos_fit])
    kept = refit.pred_dist(x[pos_ho])
    assert np.allclose(kept.mu, probe.pred_dist(x[pos_ho], max_iter=best + 1).mu)
    if best > 0:
        assert not np.allclose(kept.mu, probe.pred_dist(x[pos_ho], max_iter=best).mu)

    labels = (y > 0).astype(np.int8)
    probe_c = model._make_classifier(40, early_stopping=True)
    holdout_set = [(x[holdout], labels[holdout])]
    probe_c.fit(x[fitting], labels[fitting], eval_set=holdout_set, verbose=False)
    n_trees = probe_c.best_iteration + 1
    refit_c = model._make_classifier(n_trees, early_stopping=False)
    refit_c.fit(x[fitting], labels[fitting])
    assert np.allclose(
        refit_c.predict_proba(x[holdout]),
        probe_c.predict_proba(x[holdout], iteration_range=(0, n_trees)),
    )


def test_refit_keeps_exactly_the_best_number_of_trees_and_stages(monkeypatch):
    """R-12: after early stopping, each part is refitted with best iteration + 1 trees or
    stages: the count at which the holdout score was lowest."""
    seen = {}
    real_classifier_fit = hurdle_module.XGBClassifier.fit
    real_head_fit = hurdle_module.NGBRegressor.fit

    def classifier_fit(self, X, yy, eval_set=None, **kwargs):
        result = real_classifier_fit(self, X, yy, eval_set=eval_set, **kwargs)
        if eval_set is not None:
            seen["best_tree"] = self.best_iteration
        return result

    def head_fit(self, X, Y, X_val=None, Y_val=None, **kwargs):
        result = real_head_fit(self, X, Y, X_val=X_val, Y_val=Y_val, **kwargs)
        if X_val is not None:
            seen["best_stage"] = self.best_val_loss_itr
        return result

    monkeypatch.setattr(hurdle_module.XGBClassifier, "fit", classifier_fit)
    monkeypatch.setattr(hurdle_module.NGBRegressor, "fit", head_fit)
    x, y, unit, month = _small_problem(n_months=80)
    model = HurdleModel("count", FAST_CLASSIFIER, FAST_HEAD, 5, 1, 2)
    model.fit(x, y, unit, month, 80, 12, 1)

    assert model.classifier_.get_params()["n_estimators"] == seen["best_tree"] + 1
    assert model.head_.n_estimators == seen["best_stage"] + 1
    assert len(model.head_.base_models) == seen["best_stage"] + 1
    assert model.diagnostics_.n_trees == seen["best_tree"] + 1
    assert model.diagnostics_.n_stages == seen["best_stage"] + 1

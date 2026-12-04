"""Sampler tests (spec R-13 to R-17)."""

from __future__ import annotations

import numpy as np
import pytest

from views_dhurb.model.sampler import Purpose, draw_samples, seed_sequence


def _rng(seed: int = 0) -> np.random.Generator:
    return np.random.default_rng(seed)


# 🟩 green -------------------------------------------------------------------------------


def test_draws_follow_the_hurdle_rule():
    """Share of zeros is 1 - p; positive draws are the rounded lognormal, floored at 1."""
    n = 1
    p, mu, sigma = np.full(n, 0.3), np.full(n, 2.0), np.full(n, 0.5)
    draws = draw_samples(p, mu, sigma, 200_000, _rng())
    assert draws.shape == (1, 200_000)
    assert draws.dtype == np.float32
    assert abs((draws > 0).mean() - 0.3) < 0.005
    positive = draws[draws > 0]
    # Median of round(LogNormal(2, 0.5)) is round(exp(2)) = 7.
    assert np.median(positive) == 7
    from scipy.stats import lognorm

    expected_one = lognorm.cdf(1.5, s=0.5, scale=np.exp(2.0))
    assert abs((positive == 1).mean() - expected_one) < 0.002


def test_floor_puts_lognormal_mass_below_1_5_on_one():
    """With a tiny centre most of the lognormal lies below 1.5, and all of it maps to 1."""
    draws = draw_samples(np.array([1.0]), np.array([-3.0]), np.array([0.5]), 5_000, _rng())
    assert (draws == 1).all()


def test_rounding_is_half_to_even():
    """round_half_to_even: draws of 2.5 become 2 and 3.5 become 4 (R-13)."""

    class FixedRng:
        def random(self, size):
            return np.zeros(size)

        def lognormal(self, mean, sigma, size):
            return np.broadcast_to(np.array([[2.5, 3.5]]), size).copy()

    draws = draw_samples(np.ones(1), np.zeros(1), np.ones(1), 2, FixedRng())
    assert draws.tolist() == [[2.0, 4.0]]


# 🟫 beige -------------------------------------------------------------------------------


def test_p_zero_gives_only_zeros_and_p_one_gives_only_positives():
    p = np.array([0.0, 1.0])
    draws = draw_samples(p, np.array([1.0, 1.0]), np.array([1.0, 1.0]), 1_000, _rng())
    assert (draws[0] == 0).all()
    assert (draws[1] >= 1).all()


def test_draws_are_never_negative_and_are_integers():
    rng = _rng(3)
    n = 500
    draws = draw_samples(rng.random(n), rng.normal(0, 3, n), rng.uniform(0.01, 3, n), 64, rng)
    assert (draws >= 0).all()
    assert np.array_equal(draws, np.rint(draws))


@pytest.mark.parametrize(
    "p, mu, sigma, match",
    [
        ([1.2], [0.0], [1.0], "p must be in"),
        ([-0.1], [0.0], [1.0], "p must be in"),
        ([np.nan], [0.0], [1.0], "p must be in"),
        ([0.5], [np.inf], [1.0], "mu must be finite"),
        ([0.5], [0.0], [0.0], "sigma must be finite and > 0"),
        ([0.5], [0.0], [-1.0], "sigma must be finite and > 0"),
        ([0.5, 0.5], [0.0], [1.0], "equal length"),
    ],
)
def test_bad_parameters_are_refused(p, mu, sigma, match):
    with pytest.raises(ValueError, match=match):
        draw_samples(np.array(p), np.array(mu), np.array(sigma), 4, _rng())


# 🟥 red ---------------------------------------------------------------------------------


def test_non_finite_positive_draw_raises_and_names_the_row():
    """A draw that overflows is an error, never replaced or clipped (R-03)."""
    p = np.array([1.0, 1.0])
    mu = np.array([0.0, 800.0])  # exp(800) overflows to inf
    with pytest.raises(ValueError, match="row 1"):
        draw_samples(p, mu, np.array([1.0, 1.0]), 4, _rng())


def test_overflow_where_no_event_occurs_is_harmless():
    """An overflowing lognormal draw is unused when the Bernoulli draw is 0."""
    draws = draw_samples(np.array([0.0]), np.array([800.0]), np.array([1.0]), 8, _rng())
    assert (draws == 0).all()


def test_seed_streams_are_keyed_and_reproducible():
    a = seed_sequence(7, "lr_sb_best", 1, Purpose.SAMPLER, 500).generate_state(4)
    b = seed_sequence(7, "lr_sb_best", 1, Purpose.SAMPLER, 500).generate_state(4)
    assert np.array_equal(a, b)
    others = [
        seed_sequence(8, "lr_sb_best", 1, Purpose.SAMPLER, 500),
        seed_sequence(7, "lr_ns_best", 1, Purpose.SAMPLER, 500),
        seed_sequence(7, "lr_sb_best", 2, Purpose.SAMPLER, 500),
        seed_sequence(7, "lr_sb_best", 1, Purpose.HEAD, 500),
        seed_sequence(7, "lr_sb_best", 1, Purpose.SAMPLER, 501),
    ]
    for other in others:
        assert not np.array_equal(a, other.generate_state(4))

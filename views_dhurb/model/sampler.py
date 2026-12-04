"""The Dhurb sampler: hurdle parameters to predictive draws (spec §5, R-13 to R-17).

It also owns how every random stream in Dhurb is seeded (R-15, ADR-001 "Sampler").
"""

from __future__ import annotations

import logging
import zlib
from enum import IntEnum

import numpy as np
from numpy.typing import NDArray

logger = logging.getLogger(__name__)


class Purpose(IntEnum):
    """What a random stream is used for. Part of each stream's key (R-15)."""

    CLASSIFIER = 0
    HEAD = 1
    SAMPLER = 2


def _fail(message: str) -> None:
    logger.error(message)
    raise ValueError(message)


def seed_sequence(
    seed: int, target: str, step: int, purpose: Purpose, *extra: int
) -> np.random.SeedSequence:
    """The independent random stream for one (target, step, purpose).

    Purpose:
        Gives every random choice in Dhurb its own stream, derived from the one declared
        ``seed`` (R-15), so no global random state is used.

    Guarantees:
        The same arguments always give the same stream; different arguments give
        independent streams. The target enters by a CRC-32 of its name, not by its position
        in ``regression_targets``, so reordering the targets does not change any draw.
        ``extra`` adds further key parts; the sampler adds the forecast origin month, so
        the draws for different origins are independent.
    """
    key = (zlib.crc32(target.encode("utf-8")), int(step), int(purpose), *map(int, extra))
    return np.random.SeedSequence(entropy=seed, spawn_key=key)


def int_seed(sequence: np.random.SeedSequence) -> int:
    """A 32-bit integer seed for libraries that take an int (xgboost, ngboost)."""
    return int(sequence.generate_state(1, dtype=np.uint32)[0])


def draw_samples(
    p: NDArray[np.floating],
    mu: NDArray[np.floating],
    sigma: NDArray[np.floating],
    n_samples: int,
    rng: np.random.Generator,
) -> NDArray[np.float32]:
    """Draw ``n_samples`` predictive counts per row from the hurdle parameters.

    Purpose:
        The only place where (p, μ, σ) become draws. For each row and draw j (R-13)::

            b_j ~ Bernoulli(p)
            y_j = 0                                    if b_j == 0
            y_j = max(1, round_half_to_even(z_j)),  z_j ~ LogNormal(μ, σ)   otherwise

    Non-goals:
        No dependence between rows: draws are independent across rows given (p, μ, σ)
        (R-16). No transformation after drawing: no ``abs``, no shift by ±1, no clipping,
        and no replacement of non-finite values (R-03).

    Assumptions:
        ``p``, ``mu`` and ``sigma`` are 1-D arrays of equal length N; p in [0, 1]; mu
        finite; sigma finite and > 0.

    Guarantees:
        Returns a float32 array of shape (N, n_samples) whose values are finite,
        non-negative integers (R-17). A row with p = 0 gives only zeros; a row with p = 1
        gives only values >= 1.

    Failure:
        Raises ``ValueError`` (logged at ERROR) if a parameter breaks an assumption, or if
        a positive draw is not finite; the message names the first offending row.
    """
    p = np.asarray(p, dtype=np.float64)
    mu = np.asarray(mu, dtype=np.float64)
    sigma = np.asarray(sigma, dtype=np.float64)
    if p.ndim != 1 or mu.shape != p.shape or sigma.shape != p.shape:
        _fail(
            f"Sampler: p, mu and sigma must be 1-D arrays of equal length, got shapes "
            f"{p.shape}, {mu.shape}, {sigma.shape}."
        )
    if not (isinstance(n_samples, int) and not isinstance(n_samples, bool) and n_samples >= 1):
        _fail(f"Sampler: n_samples must be a positive int, got {n_samples!r}.")
    bad = np.flatnonzero(~np.isfinite(p) | (p < 0) | (p > 1))
    if bad.size:
        _fail(f"Sampler: p must be in [0, 1]; row {bad[0]} has p={p[bad[0]]!r}.")
    bad = np.flatnonzero(~np.isfinite(mu))
    if bad.size:
        _fail(f"Sampler: mu must be finite; row {bad[0]} has mu={mu[bad[0]]!r}.")
    bad = np.flatnonzero(~np.isfinite(sigma) | (sigma <= 0))
    if bad.size:
        _fail(f"Sampler: sigma must be finite and > 0; row {bad[0]} has sigma={sigma[bad[0]]!r}.")

    n_rows = p.shape[0]
    occurs = rng.random((n_rows, n_samples)) < p[:, None]
    z = rng.lognormal(mean=mu[:, None], sigma=sigma[:, None], size=(n_rows, n_samples))
    bad_rows = np.flatnonzero((occurs & ~np.isfinite(z)).any(axis=1))
    if bad_rows.size:
        r = bad_rows[0]
        _fail(
            f"Sampler: a positive draw is not finite in row {r} "
            f"(mu={mu[r]!r}, sigma={sigma[r]!r})."
        )
    with np.errstate(invalid="ignore", over="ignore"):
        positive = np.maximum(1.0, np.rint(z))
    draws = np.where(occurs, positive, 0.0).astype(np.float32)

    # R-17: output checks. A draw above float32's range (about 3.4e38) becomes inf in the
    # cast and is caught here.
    if not (np.isfinite(draws).all() and (draws >= 0).all()):
        _fail("Sampler: output draws are not all finite and non-negative.")
    if not np.array_equal(draws, np.rint(draws)):
        _fail("Sampler: output draws are not all integer-valued after the float32 cast.")
    return draws

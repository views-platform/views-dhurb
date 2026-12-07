"""Scoring helpers for the views-dhurb evaluation notebooks.

Every forecast is held the same way, as a ``Forecast``: one row per (origin, month, country), a
matrix of draws (rows x S), and the recorded value. Point forecasts are forecasts with S = 1.

The scores follow docs/spec.md §8 where it says how, and views-hydranet's evaluation report
(reports/2026-09-30_evaluation_learning_report.md) for the checks beyond CRPS:
- fair CRPS (spec §8.2): the pairwise term uses 1 / (2 S (S - 1));
- occurrence: Brier score and average precision of the chance of any deaths;
- AP at thresholds set by each target's own non-zero values (hydranet report §9e X2);
- activation ratio and mass ratio (hydranet §2.4): how often and how much, against reality;
- PIT for counts, non-randomised (spec §8.4, Czado et al. 2009), and central-interval coverage;
- the resolution curve (hydranet §9e X3): pairs of countries with deaths in the same month,
  grouped by how many doublings apart their deaths are, and the share ordered correctly;
- the split by conflict history before the origin (spec R-28), never by the outcome;
- the Giacomini-White test (``gw_test``): score differences averaged per target month, tested with
  a HAC variance (spec §8.5).
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import average_precision_score

INDEX = ["origin", "month_id", "country_id"]


@dataclass
class Forecast:
    name: str
    rows: pd.DataFrame  # columns origin, month_id, country_id, step, y
    draws: np.ndarray  # (len(rows), S), float32

    @property
    def S(self) -> int:
        return self.draws.shape[1]


# ---- building forecasts ----------------------------------------------------------------------


def frames_to_forecast(name: str, frames_by_origin: dict, target: str,
                       panel: pd.DataFrame) -> Forecast:
    """From ``{origin: {target: PredictionFrame}}``, keeping months that have a recorded value."""
    parts, draws = [], []
    for origin, frames in sorted(frames_by_origin.items()):
        frame = frames[target]
        ids = frame.identifiers
        parts.append(pd.DataFrame({"origin": origin, "month_id": np.asarray(ids["time"]),
                                   "country_id": np.asarray(ids["unit"])}))
        draws.append(np.asarray(frame.values, dtype=np.float32))
    rows = pd.concat(parts, ignore_index=True)
    d = np.concatenate(draws)
    # One row order for every model, so forecasts can be compared row by row.
    order = np.lexsort((rows["country_id"], rows["month_id"], rows["origin"]))
    rows, d = rows.iloc[order].reset_index(drop=True), d[order]
    if rows.duplicated(INDEX).any():
        raise ValueError(f"{name}: duplicate (origin, month, country) rows")
    y = panel[target].reindex(pd.MultiIndex.from_frame(rows[["month_id", "country_id"]]))
    keep = y.notna().to_numpy()
    rows = rows[keep].reset_index(drop=True)
    rows["y"] = y.to_numpy()[keep]
    rows["step"] = rows["month_id"] - rows["origin"]
    return Forecast(name, rows, d[keep])


def dhurb_frames(run, origins: list[int], cache_dir: Path) -> dict:
    """Dhurb's PredictionFrames per origin, cached per artifact and origin."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for origin in origins:
        path = cache_dir / f"frames_{run.artifact.stem}_origin{origin}.pkl"
        if path.exists():
            with open(path, "rb") as f:
                out[origin] = pickle.load(f)
            continue
        out[origin] = run.model.predict(run.panel, origin)
        with open(path, "wb") as f:
            pickle.dump(out[origin], f)
    return out


def history_baselines(reference: Forecast, panel: pd.DataFrame, target: str,
                      window: int = 12) -> tuple[Forecast, Forecast]:
    """Two forecasts from recorded history up to each origin, on ``reference``'s rows.

    - "last month": the value at the origin, as a point forecast (S = 1);
    - "last 12 months": the values of the ``window`` months up to and including the origin,
      as an empirical distribution (S = ``window``).
    """
    wide = panel[target].unstack("country_id")  # months x countries
    rows = reference.rows
    months = rows["origin"].to_numpy()[:, None] - np.arange(window)[None, :]
    country_pos = wide.columns.get_indexer(rows["country_id"])
    month_pos = wide.index.get_indexer(months.ravel()).reshape(months.shape)
    values = wide.to_numpy()
    hist = np.where(month_pos >= 0, values[np.clip(month_pos, 0, None), country_pos[:, None]],
                    np.nan)
    if np.isnan(hist).any():
        raise ValueError("history baseline needs every origin's last months in the panel")
    last = Forecast("last month", rows, hist[:, :1].astype(np.float32))
    mean12 = Forecast(f"last {window} months", rows, hist.astype(np.float32))
    return last, mean12


def recent_conflict(rows: pd.DataFrame, panel: pd.DataFrame, target: str,
                    window: int = 12) -> np.ndarray:
    """Spec R-28: True if the country had any month with deaths in the ``window`` months up to
    and including the origin. Defined before the forecast; never from the outcome."""
    wide = panel[target].unstack("country_id")
    any_recent = (wide > 0).rolling(window, min_periods=1).max()
    s = any_recent.stack()
    key = pd.MultiIndex.from_arrays([rows["origin"], rows["country_id"]])
    return s.reindex(key).fillna(0).to_numpy().astype(bool)


# ---- scores, per row -------------------------------------------------------------------------


def fair_crps(draws: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Fair CRPS per row (spec §8.2). For S = 1 it is the absolute error."""
    x = np.sort(draws.astype(np.float64), axis=1)
    S = x.shape[1]
    first = np.abs(x - y[:, None]).mean(axis=1)
    if S == 1:
        return first
    weights = 2 * np.arange(1, S + 1) - S - 1  # sum_i<j |x_i - x_j| = sum_i (2i - S - 1) x_(i)
    pair_sum = (x * weights).sum(axis=1)
    return first - pair_sum / (S * (S - 1))


def standard_crps(draws: np.ndarray, y: np.ndarray) -> np.ndarray:
    """The ordinary sample CRPS, pairwise term 1 / (2 S^2)."""
    x = np.sort(draws.astype(np.float64), axis=1)
    S = x.shape[1]
    weights = 2 * np.arange(1, S + 1) - S - 1
    return np.abs(x - y[:, None]).mean(axis=1) - (x * weights).sum(axis=1) / S**2


def prob_above(draws: np.ndarray, threshold: float) -> np.ndarray:
    """Share of draws strictly above ``threshold``."""
    return (draws > threshold).mean(axis=1)


def ecdf_at(draws: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Per row, the share of draws <= value."""
    return (draws <= values[:, None]).mean(axis=1)


# ---- summaries -------------------------------------------------------------------------------


def central_coverage(f: Forecast, level: float) -> float:
    """Share of rows whose recorded value lies in the central ``level`` interval of the draws.

    Counts have ties, so this uses the expected coverage of the randomised PIT: the share of
    the PIT's uniform interval [F(y - 1), F(y)] that falls inside [(1 - level)/2, (1 + level)/2].
    A calibrated forecast scores ``level``.
    """
    y = f.rows["y"].to_numpy()
    lo, hi = ecdf_at(f.draws, y - 1), ecdf_at(f.draws, y)
    a, b = (1 - level) / 2, (1 + level) / 2
    width = hi - lo
    inside = np.clip(np.minimum(hi, b) - np.maximum(lo, a), 0, None)
    share = np.where(width > 0, inside / np.where(width > 0, width, 1), 0.0)
    return float(share.mean())


def pit_histogram(f: Forecast, bins: int = 10, mask: np.ndarray | None = None) -> np.ndarray:
    """Non-randomised PIT histogram for counts (Czado et al. 2009); flat at 1 when calibrated."""
    y = f.rows["y"].to_numpy()
    lo, hi = ecdf_at(f.draws, y - 1), ecdf_at(f.draws, y)
    if mask is not None:
        lo, hi = lo[mask], hi[mask]
    u = np.linspace(0, 1, bins + 1)
    width = np.where(hi > lo, hi - lo, 1.0)
    cdf = np.clip((u[None, :] - lo[:, None]) / width[:, None], 0, 1)
    cdf = np.where((hi == lo)[:, None], (u[None, :] >= hi[:, None]).astype(float), cdf)
    mean_cdf = cdf.mean(axis=0)
    return np.diff(mean_cdf) * bins


def summary_table(forecasts: list[Forecast], mask: np.ndarray | None = None) -> pd.DataFrame:
    """One row per forecast: the scores of the module docstring, over the same rows."""
    out = {}
    for f in forecasts:
        rows, d = f.rows, f.draws
        if mask is not None:
            rows, d = rows[mask], d[mask]
        g = Forecast(f.name, rows, d)
        y = rows["y"].to_numpy()
        event = y > 0
        crps = fair_crps(d, y)
        p_any = prob_above(d, 0)
        mean = d.mean(axis=1)
        out[f.name] = {
            "S": f.S,
            "fair CRPS": crps.mean(),
            "  on months without deaths": crps[~event].sum() / len(y),
            "  on months with deaths": crps[event].sum() / len(y),
            "Brier, any deaths": ((p_any - event) ** 2).mean(),
            "AP, any deaths": average_precision_score(event, p_any) if event.any() else np.nan,
            "activation ratio": p_any.sum() / max(event.sum(), 1),
            "mass ratio": mean.sum() / max(y.sum(), 1),
            "size ratio (median, months with deaths)": np.median(mean[event] / y[event])
            if event.any() else np.nan,
            "50% interval coverage": central_coverage(g, 0.5),
            "90% interval coverage": central_coverage(g, 0.9),
        }
    table = pd.DataFrame(out)
    table.loc["rows"] = len(forecasts[0].rows) if mask is None else int(mask.sum())
    table.loc["share of months without deaths"] = (
        (forecasts[0].rows["y"].to_numpy() == 0)[mask if mask is not None else slice(None)].mean())
    return table


def by_step(forecasts: list[Forecast], score) -> pd.DataFrame:
    """``score(forecast_subset) -> float`` per step, one column per forecast."""
    steps = np.sort(forecasts[0].rows["step"].unique())
    out = {}
    for f in forecasts:
        s = f.rows["step"].to_numpy()
        out[f.name] = [score(Forecast(f.name, f.rows[s == k], f.draws[s == k])) for k in steps]
    return pd.DataFrame(out, index=pd.Index(steps, name="step"))


def mean_fair_crps(f: Forecast) -> float:
    return float(fair_crps(f.draws, f.rows["y"].to_numpy()).mean())


def ap_any(f: Forecast) -> float:
    event = f.rows["y"].to_numpy() > 0
    return float(average_precision_score(event, prob_above(f.draws, 0))) if event.any() else np.nan


def thresholds_from_events(y: np.ndarray, percentiles=(50, 80, 95)) -> dict[int, float]:
    """Deaths at percentiles of the non-zero recorded values (hydranet report §9e X2)."""
    positive = y[y > 0]
    return {p: float(np.percentile(positive, p)) for p in percentiles}


def ap_at_thresholds(forecasts: list[Forecast], thresholds: dict[int, float]) -> pd.DataFrame:
    """AP for 'deaths >= threshold', scored by each forecast's chance of reaching it."""
    out = {}
    y = forecasts[0].rows["y"].to_numpy()
    for f in forecasts:
        out[f.name] = {f"{p}th pct (>= {t:g})": average_precision_score(
            y >= t, prob_above(f.draws, t - 1e-9)) for p, t in thresholds.items()}
    table = pd.DataFrame(out)
    table["share of rows at or above"] = [(y >= t).mean() for t in thresholds.values()]
    return table


# ---- the resolution curve --------------------------------------------------------------------

DOUBLING_BINS = [0, 0.5, 1, 2, 3, 5, 8, np.inf]


def resolution_curve(forecasts: list[Forecast], step: int = 1) -> pd.DataFrame:
    """Share of pairs ordered correctly by the forecast mean, by the true gap in doublings.

    Pairs: two countries, both with deaths in the same month, forecast from the same origin
    at ``step``. Pairs with equal deaths are dropped. A tie in the forecast counts one half.
    """
    base = forecasts[0].rows
    sel = (base["step"] == step).to_numpy() & (base["y"] > 0).to_numpy()
    keys = base.loc[sel, ["origin", "month_id"]].to_numpy()
    y = base.loc[sel, "y"].to_numpy()
    means = {f.name: f.draws[sel].mean(axis=1) for f in forecasts}
    gaps, right = [], {name: [] for name in means}
    for key in np.unique(keys, axis=0):
        idx = np.flatnonzero((keys == key).all(axis=1))
        i, j = np.triu_indices(len(idx), 1)
        a, b = idx[i], idx[j]
        keep = y[a] != y[b]
        a, b = a[keep], b[keep]
        gaps.append(np.abs(np.log2(y[a]) - np.log2(y[b])))
        sign_true = np.sign(y[a] - y[b])
        for name, m in means.items():
            sign_pred = np.sign(m[a] - m[b])
            right[name].append(np.where(sign_pred == 0, 0.5, (sign_pred == sign_true) * 1.0))
    gap = np.concatenate(gaps)
    names = [f"{lo:g}-{hi:g} doublings" for lo, hi in zip(DOUBLING_BINS[:-1], DOUBLING_BINS[1:])]
    labels = np.array(names)[np.digitize(gap, DOUBLING_BINS[1:-1])]
    table = pd.DataFrame({name: pd.Series(np.concatenate(v)).groupby(labels).mean()
                          for name, v in right.items()})
    table["pairs"] = pd.Series(gap).groupby(labels).size()
    return table.reindex([n for n in names if n in table.index])


# ---- paired comparison -----------------------------------------------------------------------


def gw_test(a: Forecast, b: Forecast, lag: int = 12) -> dict:
    """Unconditional Giacomini-White test of equal mean fair CRPS (spec §8.5).

    The per-row differences (a - b) are averaged per target month, giving one series over the
    test window; its mean is tested with a Newey-West (Bartlett) HAC variance with ``lag`` lags,
    which covers the overlap of the 13 origins. Negative means ``a`` scores better.
    """
    y = a.rows["y"].to_numpy()
    if not (a.rows[INDEX].to_numpy() == b.rows[INDEX].to_numpy()).all():
        raise ValueError("the two forecasts are not on the same rows")
    diff = fair_crps(a.draws, y) - fair_crps(b.draws, y)
    series = pd.Series(diff).groupby(a.rows["month_id"].to_numpy()).mean().sort_index()
    d = series.to_numpy()
    n = len(d)
    centred = d - d.mean()
    var = centred @ centred / n
    for k in range(1, lag + 1):
        var += 2 * (1 - k / (lag + 1)) * (centred[k:] @ centred[:-k]) / n
    se = np.sqrt(var / n)
    t = d.mean() / se
    p = 2 * stats.norm.sf(abs(t))
    half = stats.norm.ppf(0.975) * se
    return {"mean difference": d.mean(), "95% interval": (d.mean() - half, d.mean() + half),
            "t": t, "p": p, "months": n, "lag": lag}


# ---- the benchmark ---------------------------------------------------------------------------


def benchmark_frames(model_dir: Path, origins: list[int], n_steps: int = 36) -> dict:
    """PredictionFrames of a views-baseline model (such as ashen_condor) per origin.

    Loads the newest calibration artifact and calls its ``predict`` once per origin; origin i of
    ``origins`` is the pipeline's sequence number i. The artifact's own saved data is used.
    """
    artifact = sorted((model_dir / "artifacts").glob("calibration_model_*.pkl"))[-1]
    with open(artifact, "rb") as f:
        model = pickle.load(f)
    panel = pd.read_parquet(model_dir / "data" / "raw" / "calibration_datafactory_df.parquet")
    out = {}
    for i, origin in enumerate(origins):
        frames = model.predict(df=panel, sequence_number=i, output_length=n_steps)
        first = min(int(np.min(f.identifiers["time"])) for f in frames.values())
        if first != origin + 1:
            raise ValueError(f"sequence {i}: first forecast month {first}, expected {origin + 1}")
        out[origin] = frames
    return out


def pipeline_month_means(model_dir: Path, model_name: str, target: str) -> pd.Series:
    """The pipeline's saved month-wise CRPS for one target (views-evaluation's standard CRPS)."""
    folder = (model_dir / "data" / "generated" / model_name / "calibration"
              / f"metricframe_{target}")
    values = np.load(folder / "values.npy")[:, 0]
    ids = np.load(folder / "identifiers.npz")
    frame = pd.DataFrame({k: ids[k] for k in ids.files}).assign(value=values)
    month = frame[(frame["eval_type"] == "month-wise") & (frame["metric"] == "CRPS")]
    month = month[month["group_id"].str[5:].str.isdigit()]
    return pd.Series(month["value"].to_numpy(), index=month["group_id"].str[5:].astype(int))

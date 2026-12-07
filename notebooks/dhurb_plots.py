"""Helpers for the views-dhurb notebooks: load a run, forecast from it, draw maps and timelines.

Kept beside the notebooks, not in the package: plotting is for looking at results, and the
package stays free of matplotlib.

Country maps are drawn on the PRIO-GRID: each 0.5-degree cell is coloured with the value of the
country it belongs to (FAO GAUL level 0, by area majority, from views-datafactory's raw files).
That needs no map file and uses the same country codes as the data factory's country-month data.
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import Normalize

TARGET_LABELS = {
    "lr_sb_best": "State-based",
    "lr_ns_best": "Non-state",
    "lr_os_best": "One-sided",
}
SUMMARY_QUANTILES = (0.05, 0.25, 0.5, 0.75, 0.95)


def month_label(month_id: int) -> str:
    """VIEWS month_id to 'YYYY-MM' (month 1 is January 1980)."""
    year, month = divmod(int(month_id) - 1, 12)
    return f"{1980 + year}-{month + 1:02d}"


# ---- loading a run ----------------------------------------------------------------------------


@dataclass
class Run:
    model: object  # a fitted views_dhurb DhurbModel
    panel: pd.DataFrame  # (month_id, country_id) x targets: what the run fetched
    artifact: Path


def load_run(model_dir: Path, run_type: str = "calibration") -> Run:
    """The newest artifact of ``run_type`` in a views-models model folder, and the data it used."""
    artifacts = sorted((model_dir / "artifacts").glob(f"{run_type}_model_*.pkl"))
    if not artifacts:
        raise FileNotFoundError(f"no {run_type} artifact in {model_dir / 'artifacts'}")
    data = model_dir / "data" / "raw" / f"{run_type}_datafactory_df.parquet"
    if not data.exists():
        raise FileNotFoundError(f"no {run_type} data at {data}")
    with open(artifacts[-1], "rb") as f:
        model = pickle.load(f)
    return Run(model=model, panel=pd.read_parquet(data), artifact=artifacts[-1])


# ---- forecasting --------------------------------------------------------------------------------


def forecast_summary(run: Run, origin: int) -> dict[str, pd.DataFrame]:
    """Forecast from ``origin`` and summarise the draws per (month, country).

    Returns ``{target: DataFrame}`` indexed by (month_id, country_id) with columns ``mean``,
    ``q05`` ... ``q95`` (quantiles of the draws), ``p_any`` (share of draws above zero) and
    ``step``.
    """
    frames = run.model.predict(run.panel, origin)
    out = {}
    for target, frame in frames.items():
        draws = np.asarray(frame.values, dtype=float)
        ids = frame.identifiers
        index = pd.MultiIndex.from_arrays(
            [np.asarray(ids["time"]), np.asarray(ids["unit"])], names=["month_id", "country_id"]
        )
        summary = pd.DataFrame(
            np.quantile(draws, SUMMARY_QUANTILES, axis=1).T,
            index=index,
            columns=[f"q{round(q * 100):02d}" for q in SUMMARY_QUANTILES],
        )
        summary.insert(0, "mean", draws.mean(axis=1))
        summary["p_any"] = (draws > 0).mean(axis=1)
        summary["step"] = summary.index.get_level_values("month_id") - origin
        out[target] = summary
    return out


def forecasts_by_origin(run: Run, origins: list[int], cache_dir: Path) -> dict[int, dict]:
    """``forecast_summary`` for several origins, cached on disk per artifact and origin."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    result = {}
    for origin in origins:
        path = cache_dir / f"{run.artifact.stem}_origin{origin}.pkl"
        if path.exists():
            with open(path, "rb") as f:
                result[origin] = pickle.load(f)
            continue
        result[origin] = forecast_summary(run, origin)
        with open(path, "wb") as f:
            pickle.dump(result[origin], f)
    return result


# ---- country lookup and maps --------------------------------------------------------------------


def country_lookup(datafactory_raw: Path, codes: np.ndarray) -> tuple[pd.DataFrame, pd.Series]:
    """PRIO-GRID cells with their country code, and a code -> country name Series.

    Only cells of countries in ``codes`` are kept. Names come from GAUL's per-cell name file:
    the most common name among a country's cells.
    """
    code = pd.read_parquet(datafactory_raw / "gaul_admin_area_majority" / "gaul0_code.parquet")
    name = pd.read_parquet(datafactory_raw / "gaul_admin" / "gaul0_name.parquet")
    cells = code.rename(columns={"value": "country_id"})
    cells = cells[cells["country_id"].isin(codes)].copy()
    cells["country_id"] = cells["country_id"].astype(int)
    gid = cells["gid"].to_numpy() - 1
    cells["row"], cells["col"] = gid // 720, gid % 720  # row 0 is the southernmost band
    named = code.merge(name, on="gid", suffixes=("_code", "_name"))
    names = named.groupby("value_code")["value_name"].agg(lambda s: s.mode().iloc[0])
    names.index = names.index.astype(int)
    return cells, names


def country_map(
    values: pd.Series,
    cells: pd.DataFrame,
    ax: plt.Axes,
    *,
    norm: Normalize | None = None,
    cmap: str = "YlOrRd",
    log: bool = True,
    title: str = "",
    colorbar: bool = True,
):
    """Colour every grid cell with its country's value. ``values`` is indexed by country_id.

    Countries without a value stay grey; ``log`` draws log(1 + value).
    """
    grid = np.full((360, 720), np.nan)
    v = cells["country_id"].map(values).to_numpy(dtype=float)
    grid[cells["row"].to_numpy(), cells["col"].to_numpy()] = np.log1p(v) if log else v
    # Rows 60 to 350 are latitudes -60 to 85: Antarctica and the far north are cut off.
    image = np.ma.masked_invalid(grid[60:350])
    colour = plt.get_cmap(cmap).copy()
    colour.set_bad("#e6e6e6")
    im = ax.imshow(image, origin="lower", extent=(-180, 180, -60, 85), cmap=colour, norm=norm)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(title, fontsize=10)
    if colorbar:
        bar = plt.colorbar(im, ax=ax, fraction=0.025, pad=0.01)
        bar.set_label("log(1 + deaths)" if log else "")
    return im


def shared_log_norm(*series: pd.Series) -> Normalize:
    """One log(1 + x) colour scale over several value Series, so panels are comparable."""
    top = max(float(np.nanmax(s.to_numpy(dtype=float))) for s in series)
    return Normalize(vmin=0.0, vmax=np.log1p(max(top, 1.0)))


# ---- timelines -------------------------------------------------------------------------------


def timeline(
    ax: plt.Axes,
    observed: pd.Series,
    path: pd.DataFrame | None = None,
    step_one: pd.DataFrame | None = None,
    *,
    origin: int | None = None,
    title: str = "",
):
    """One country's recorded deaths, with a forecast fan and one-month-ahead forecasts.

    ``observed`` is indexed by month_id. ``path`` is one origin's summary for this country
    (indexed by month_id): its median and 50% and 90% bands are drawn. ``step_one`` holds
    the step-1 forecast from each origin (indexed by month_id), drawn as dots.
    The y axis is log(1 + deaths), with tick labels in deaths.
    """
    f = np.log1p
    ax.plot(observed.index, f(observed.to_numpy(dtype=float)), color="black", lw=1.0,
            label="recorded")
    if path is not None:
        months = path.index.to_numpy()
        ax.fill_between(months, f(path["q05"]), f(path["q95"]), color="tab:orange", alpha=0.2,
                        lw=0, label="90% band")
        ax.fill_between(months, f(path["q25"]), f(path["q75"]), color="tab:orange", alpha=0.4,
                        lw=0, label="50% band")
        ax.plot(months, f(path["q50"]), color="tab:orange", lw=1.2, label="median")
    if step_one is not None:
        ax.scatter(step_one.index, f(step_one["q50"]), s=12, color="tab:blue", zorder=3,
                   label="1 month ahead, median")
    if origin is not None:
        ax.axvline(origin + 0.5, color="grey", lw=0.8, ls="--")
    ticks = np.array([0, 1, 10, 100, 1_000, 10_000, 100_000])
    ax.set_yticks(f(ticks))
    ax.set_yticklabels([f"{t:,}" for t in ticks])
    ax.set_ylim(bottom=-0.1)
    top = max(ax.get_ylim()[1], f(10))
    ax.set_ylim(top=top)
    ax.set_title(title, fontsize=10)
    first, last = int(observed.index.min()), int(observed.index.max())
    xt = [m for m in range(first, last + 1) if m % 12 == 1]
    ax.set_xticks(xt)
    ax.set_xticklabels([month_label(m)[:4] for m in xt], fontsize=8)

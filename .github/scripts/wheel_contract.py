"""Check that an INSTALLED views-dhurb wheel is complete and works.

Run it with the interpreter of a fresh virtual environment into which the wheel, and its
dependencies from real PyPI, were installed:

    /tmp/verify/bin/python -I .github/scripts/wheel_contract.py --version 0.1.0

``-I`` matters: without it, ``python`` may put the current directory first on ``sys.path``,
and from the repository root that would import the working tree instead of the wheel. The
``purelib`` check below fails loudly if that happens anyway.

Used by two workflows, so the two checks cannot drift apart:
- ``run_tests.yml`` (job ``build``): on every pull request, against the freshly built wheel;
- ``publish_package.yml``: against the wheel downloaded back from TestPyPI, before real PyPI.

Each check raises ``SystemExit`` with a message, never ``assert`` (stripped under ``-O``).
"""

from __future__ import annotations

import argparse
import importlib
import sysconfig
from importlib.metadata import metadata, version

DISTRIBUTION = "views-dhurb"
MODULES = (
    "views_dhurb",
    "views_dhurb.model",
    "views_dhurb.model.dhurb_config",
    "views_dhurb.model.sampler",
    "views_dhurb.model.hurdle_model",
    "views_dhurb.model.frame_boundary",
    "views_dhurb.model.dhurb_model",
    "views_dhurb.manager",
    "views_dhurb.manager.dhurb_manager",
)


def fail(message: str) -> None:
    raise SystemExit(f"wheel contract FAILED: {message}")


def check_metadata(expected_version: str) -> None:
    installed = version(DISTRIBUTION)
    if installed != expected_version:
        fail(f"installed {DISTRIBUTION} is {installed}, expected {expected_version}")
    meta = metadata(DISTRIBUTION)
    licence = meta.get("License-Expression") or meta.get("License")
    if licence != "MIT":
        fail(f"licence metadata is {licence!r}, expected 'MIT'")
    print(f"OK metadata: {DISTRIBUTION} {installed}, licence {licence}")


def check_modules(expected_version: str) -> None:
    purelib = sysconfig.get_paths()["purelib"]
    for name in MODULES:
        module = importlib.import_module(name)
        path = getattr(module, "__file__", None) or ""
        if not path.startswith(purelib):
            fail(f"{name} was imported from {path!r}, not from the installed wheel in {purelib}")
    from views_dhurb.model.dhurb_model import package_version

    if package_version() != expected_version:
        fail(f"package_version() says {package_version()}, expected {expected_version}")
    from views_pipeline_core.managers.model import ForecastingModelManager

    from views_dhurb.manager.dhurb_manager import DhurbManager

    if not issubclass(DhurbManager, ForecastingModelManager):
        fail("DhurbManager is not a ForecastingModelManager")
    print(f"OK modules: {len(MODULES)} imported from {purelib}")


def check_fit_and_predict() -> None:
    """A tiny fit and forecast, so the model code runs against the real dependencies."""
    import numpy as np
    import pandas as pd
    from views_frames import PredictionFrame

    from views_dhurb.model import DhurbModel

    targets = ["lr_sb_best", "lr_ns_best", "lr_os_best"]
    rng = np.random.default_rng(0)
    months, units = np.arange(100, 172), np.arange(1, 21) * 10
    data = {}
    for target in targets:
        active = rng.random((len(months), len(units))) < 0.4
        size = np.maximum(1, np.rint(rng.lognormal(1.5, 1.0, active.shape)))
        data[target] = np.where(active, size, 0.0).ravel()
    index = pd.MultiIndex.from_product([months, units], names=["month_id", "country_id"])
    panel = pd.DataFrame(data, index=index)

    config = {
        "name": "wheel_contract",
        "algorithm": "DhurbModel",
        "level": "cm",
        "creator": "wheel_contract",
        "regression_targets": targets,
        "regression_sample_metrics": ["CRPS"],
        "steps": [1, 2],
        "time_steps": 2,
        "rolling_origin_stride": 1,
        "prediction_format": "prediction_frame",
        "skip_predictions_delivery": True,
        "features": targets,
        "n_samples": 8,
        "seed": 1,
        "min_positive_rows": 5,
        "early_stopping_months": 12,
        "classifier": {
            "max_depth": 2,
            "learning_rate": 0.3,
            "subsample": 0.8,
            "max_estimators": 10,
            "early_stopping_rounds": 3,
            "n_jobs": 1,
            "eval_metric": "logloss",
            "scale_pos_weight": 1,
        },
        "head": {
            "learning_rate": 0.1,
            "max_stages": 10,
            "base_max_depth": 2,
            "early_stopping_rounds": 3,
            "score": "CRPScore",
        },
    }
    origin = int(months.max())
    frames = DhurbModel(config).fit(panel).predict(panel, origin)
    if sorted(frames) != sorted(targets):
        fail(f"predict returned targets {sorted(frames)}, expected {sorted(targets)}")
    for target, frame in frames.items():
        if not isinstance(frame, PredictionFrame):
            fail(f"{target}: predict returned {type(frame).__name__}, not a PredictionFrame")
        values = frame.values
        if values.shape != (2 * len(units), 8):
            fail(f"{target}: draws have shape {values.shape}, expected {(2 * len(units), 8)}")
        if not (np.isfinite(values).all() and (values >= 0).all()):
            fail(f"{target}: draws are not all finite and non-negative")
        if not np.array_equal(values, np.rint(values)):
            fail(f"{target}: draws are not whole numbers")
    print(f"OK fit and predict: {len(frames)} targets, {values.shape} draws each")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True, help="the version that must be installed")
    expected = parser.parse_args().version
    check_metadata(expected)
    check_modules(expected)
    check_fit_and_predict()
    print("wheel contract OK")


if __name__ == "__main__":
    main()

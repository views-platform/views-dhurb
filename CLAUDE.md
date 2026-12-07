# CLAUDE.md — views-dhurb

## Clean-room rule (read first, applies to every session)

views-dhurb is implemented **only from `docs/spec.md`**. It must contain no code written by,
copied from, or paraphrased from the views-stepshifter Hurdle/Shurf models or any other code by
the developer Dylan (GitHub `smellycloud`). This is a hard boundary set by the maintainer.

The session that wrote the spec had read that code, so it wrote the spec only. The implementing
session must not read the forbidden sources below. If the spec is unclear, ask the maintainer or
amend the spec; never look at the forbidden code to find out "how it was done".

### Forbidden sources (do not open, grep, or copy from)

- **views-stepshifter**: the whole repository, including `views_stepshifter/models/shurf_model.py`,
  `views_stepshifter/models/hurdle_model.py`, and the branch `feature/multiple_targets`.
- **views-r2darts2**: the whole repository.
- **views-pipeline-core**: `templates/` and `PackageManager` (the package and model scaffolds).
- **views-models**: `tools/scaffold/` (package and model scaffold builders).

### Allowed sources

- `docs/spec.md` (authoritative) and the papers and claims it cites in the library
  (`/home/simon/dev/library`).
- **views-baseline**: the structural template (layout, manager adapter, tests, CI).
- **views-frames**: `PredictionFrame`, `SpatioTemporalIndex`, `SpatialLevel`.
- **views-evaluation**: metrics and their input format.
- **views-pipeline-core**: the public interface of `ForecastingModelManager` and the helpers the
  spec names. Subclass it in exactly one file (`views_dhurb/manager/dhurb_manager.py`); do not
  copy code from it.
- Public documentation of xgboost and ngboost.

## Architecture rule

`views_dhurb/model/` never imports `views_pipeline_core`. Only the single adapter
`views_dhurb/manager/dhurb_manager.py` does. This keeps the model testable on its own and keeps the
contact with pipeline-core to one file (spec section 7).

## Working conventions

- Branches: `main` (releases), `development` (integration), feature branches into `development`.
- Merging a PR into `development` needs no OK during the set-up phase (maintainer, 2026-12-07).
  Merging into `main`, and every release, needs the maintainer's OK.
- Tests: pytest; lint: `uvx ruff check .`; CI is `.github/workflows/run_tests.yml`.
- Releases: follow `docs/guides/publishing-to-pypi.md` (TestPyPI first, then PyPI). A
  release needs the maintainer's OK.
- Resource limits on the maintainer's machine: at most 4 workers, one heavy experiment at a time.

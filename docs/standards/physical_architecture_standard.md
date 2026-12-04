# Physical Architecture Standard: views-dhurb

This standard sets where files live, so that the directory tree shows what the package does (ADR-001) and which way dependencies point (ADR-002).

---

## 1. One class, one file

**Every non-trivial class lives in its own file, named after the class in `snake_case`.**

- **Correct:** `HurdleModel` lives in `hurdle_model.py`.
- **Incorrect:** several unrelated classes bundled in one module.
- **Exception:** trivial data containers, or exceptions belonging to one class, may share its file.

---

## 2. Directory ontology

Directories follow the categories of ADR-001:

- `views_dhurb/model/`: the hurdle model, the sampler, the configuration contract and the frame boundary. Never imports `views_pipeline_core`.
- `views_dhurb/manager/`: the single pipeline adapter, `dhurb_manager.py`.
- `tests/`: tests. Each test names its stance (ADR-005).
- `docs/`: the specification, ADRs, CICs, protocols and standards.

**No `utils/`, `helpers/` or `common/` modules.** Code goes in the category it belongs to. If it fits none, ADR-001 is amended first.

---

## 3. Imports

- No `from module import *`.
- The dependency graph stays acyclic (ADR-002). `model/` never imports `manager/`.

---

## 4. Enforcement

Checked in review, and by the import test ADR-002 requires for `model/`.

*Adapted 2026-12-04 from the base_docs template. Removed: its generic directory list; its "symmetrical hubs" (`utils/patches.py`, `utils/callbacks.py`), which would create the `utils` modules section 2 forbids; and its reference to an ADR-025 that does not exist here.*

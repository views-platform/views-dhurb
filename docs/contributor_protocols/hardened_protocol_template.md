# The Hardened Protocol: views-dhurb

The engineering and numerical standards for contributions to views-dhurb, a probabilistic forecasting model whose draws are scored and compared against other models. They apply on top of the carbon- and silicon-based contributor protocols.

---

## 1. Core principles

### A. Declarations, not inference (ADR-003)
Every parameter that changes what a result means is declared in the model's configuration and checked by the configuration contract (ADR-001, ADR-009): targets, steps, sample count S, spatial level, seed, learner settings.
- **Prohibited:** logic based on file names, directory structure, column-name prefixes or array shapes.

### B. Fail loud (ADR-003, ADR-008)
Broken invariants raise immediately, with a message naming what is wrong.
- **Prohibited:** `nan_to_num`, silent clipping, `abs()` or `+1` adjustments that hide invalid values, and fallback defaults for semantic parameters.

### C. Numerical checks at the boundaries (ADR-009)
- Input features and targets are checked for NaN and infinite values on entry. They are refused, never silently filled.
- Draws are checked before output: finite, non-negative, integer-valued, shape N × S.

### D. Reproducibility
- All randomness (learners and sampler) comes from generators seeded from the declared seed. No global random state.
- The same configuration, data and seed give byte-identical draws. A test checks this.

---

## 2. Adding or changing a component

1. If the change alters what the model does, amend `docs/spec.md` first.
2. Declare any new parameter in the configuration contract.
3. Follow the physical architecture standard (one class per file, correct directory).
4. Write or update the intent contract (ADR-006).
5. Add tests from each stance that applies (ADR-005).

---

## 3. Testing stances (ADR-005)

- 🟩 **Green:** a simulation from a known hurdle-lognormal process is recovered (p, μ, σ within tolerance); output shapes and types match the contract.
- 🟫 **Beige:** missing or invalid configuration keys are refused with a clear message; a target with no positive months in training; a single country.
- 🟥 **Red:** NaN or infinite inputs; future target values leaking into the features; a stale saved model loaded with a different configuration.

*Adapted 2026-12-04 from the base_docs hardened protocol template. Removed: references to ADR-010 ("numerical airlock") and ADR-025, which do not exist here; "symmetrical hubs"; "hardware self-healing", which does not apply to a CPU tree model.*

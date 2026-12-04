# ADR-001: Ontology of the Repository

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

Without a declared list of what kinds of things exist in a repository, concepts stay implicit, abstractions get overloaded, and meaning lives only in its authors' heads. A reader then cannot tell from the directory tree what the system does or where a fact is owned.

---

## Decision

The repository declares a **short, closed list of categories**: the kinds of thing that may exist in it. Something that fits no category is redesigned, or the list is changed by amending this ADR.

The directory tree follows the categories, so that it shows what the system does, not which frameworks it uses.

---

## Core Ontological Categories

views-dhurb is a VIEWS model package: a direct multi-step, multi-target hurdle model for zero-inflated conflict fatality counts (`docs/spec.md`). It has seven categories. Each states its purpose, its authority (ADR-003), the knowledge it owns alone, and what it must not contain. How stable each must be is ADR-004's question, which is deferred; the notes on expected change below are information, not rules.

1. **Specification** (`docs/spec.md`)
   - *Purpose:* states what Dhurb is and must do. It is the only input the implementation is written from (clean room, see `CLAUDE.md`).
   - *Authority:* authoritative for intent.
   - *Owns alone:* the model definition, the requirements (R-xx) and the acceptance rule.
   - *Must not contain:* code, or descriptions of the code of the model it replaces.

2. **Hurdle model** (`views_dhurb/model/`)
   - *Purpose:* for one target and one forecast step, fits the occurrence classifier (probability of any fatalities) and the lognormal intensity head on positive months, and returns their parameters (p, μ, σ) for new rows.
   - *Authority:* authoritative for predicted parameters.
   - *Owns alone:* which learners are used and how they are fitted; which training rows each part sees.
   - *Must not contain:* imports of views-pipeline-core; sampling; knowledge of artifacts, run types or file paths.

3. **Sampler** (`views_dhurb/model/`)
   - *Purpose:* turns (p, μ, σ) into S predictive draws per row.
   - *Authority:* authoritative for what a draw means.
   - *Owns alone:* the mixture rule, the rounding rule, the floor at 1 for positive draws, and how the random generator is seeded.
   - *Must not contain:* fitting; imports of views-pipeline-core.

4. **Configuration contract** (`views_dhurb/model/`)
   - *Purpose:* lists the keys a Dhurb run must declare, and refuses a run in which one is missing or invalid (ADR-009).
   - *Authority:* authoritative for which keys are required.
   - *Owns alone:* required keys, their types and their allowed values.
   - *Must not contain:* defaults for semantic parameters (ADR-009 §3).

5. **Frame boundary** (`views_dhurb/model/`)
   - *Purpose:* converts input data into arrays for the hurdle model, and arrays of draws into views-frames `PredictionFrame`s.
   - *Authority:* derived.
   - *Owns alone:* the mapping between index levels (month, country or grid cell) and array rows.
   - *Must not contain:* modelling decisions.

6. **Pipeline adapter** (`views_dhurb/manager/dhurb_manager.py`)
   - *Purpose:* the single subclass of views-pipeline-core's `ForecastingModelManager`. It routes train, evaluate and forecast calls to the model, and model outputs back to the pipeline.
   - *Authority:* derived: it adds no prediction logic.
   - *Owns alone:* every import of views-pipeline-core, and the mapping from pipeline run types and partitions to model calls.
   - *Must not contain:* model logic, sampling, or target-specific rules.
   - Expected to change whenever views-pipeline-core changes.

7. **Artifacts** (written to the model folder the pipeline provides)
   - *Purpose:* the persisted fitted models for every (target, step).
   - *Authority:* authoritative for fitted state; derived from training data and configuration.
   - *Owns alone:* the saved format and the file naming.
   - *Must not contain:* configuration that is not checked against the run's declared configuration on load (ADR-003, "Known-stale artifacts").

**Knowledge that appears in more than one category (the leakage inventory), and its owner:**

- **Target names:** owned by the configuration contract; read by the frame boundary and the adapter.
- **Set of forecast steps (1–36):** owned by the configuration contract.
- **Sample count S:** owned by the configuration contract; used by the sampler and the frame boundary.
- **Spatial level (cm or pgm):** owned by the declared configuration; the frame boundary maps it to `SpatialLevel`, and nothing infers it from index names.

These are kinds, not stages: the run order (load, fit, sample, convert, save) cuts across them.

---

## Explicit Non-Entities

Not allowed as first-class concepts:

- Semantics that exist only by inference or naming convention (ADR-003).
- Objects that mix several categories.
- **False abstractions**: an abstraction that hides something its caller needs to know. Hiding implementation detail is the point of a module; hiding what the caller depends on is the defect.

---

## Consequences

- **Positive:** A shared vocabulary. A clear review question for every new abstraction: which category is it, and what does it own?
- **Negative:** The list has to be maintained. Some changes wait until a concept is placed.

---

## Backing

- Martin (2017, *Clean Architecture*, ch. 21, "Screaming Architecture", Conclusion): "Your architecture should tell readers about the system, not about the frameworks you used in your system." The architecture should make plain what the application is for.
- Ousterhout (2018, *A Philosophy of Software Design*, ch. 5, §5.2): "Information leakage occurs when a design decision is reflected in multiple modules. This creates a dependency between the modules: any change to that design decision will require changes to all of the involved modules." This is why each piece of knowledge has one owning category.
- Ousterhout (2018, ch. 5, §5.3): in temporal decomposition, the structure follows the order in which operations happen; because "most design decisions manifest themselves at several different times over the life of the application", it "often results in information leakage". Hence kinds, not stages.
- Ousterhout (2018, ch. 4, §4.3): "An abstraction that omits important details is a false abstraction: it might appear simple, but in reality it isn't." And: "The more unimportant details that are omitted from an abstraction, the better."
- Kleppmann (2017, *Designing Data-Intensive Applications*, Part III introduction, "Systems of Record and Derived Data"): a system of record holds the authoritative version of the data, derived data can be recreated from it, and "If there is any discrepancy between another system and the system of record, then the value in the system of record is (by definition) the correct one." This is the source of the authoritative-or-derived field.
- No source in the library prescribes a closed list of categories. That part rests on this project's choice.

Citations checked against the source on 04-12-2026 with the library's verification step.

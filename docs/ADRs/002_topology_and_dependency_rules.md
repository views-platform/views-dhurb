# ADR-002: Topology and Dependency Rules

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

Systems become hard to change less through wrong logic than through dependencies nobody chose: policy that imports a file format, two modules that import each other, two scripts that agree on a column name nobody owns. A rule is needed for who may depend on whom.

---

## Decision

**Dependencies point toward policy.** "Level" is distance from input and output: the domain rules are the highest level; file access, databases, network calls, user interfaces and frameworks are the lowest. Source-code dependencies point from low level to high level, never the reverse.

- **No cycles.** The dependency graph between components stays acyclic. The grouping itself is expected to change as the system grows; what is enforced is the direction and the absence of cycles, not a fixed diagram.
- **Components gather what changes together.** Code that changes for the same reasons at the same times sits in one component; code that changes for different reasons is separated.
- **Interfaces only where a boundary is crossed against the direction.** Where policy must call a detail, the policy declares an interface and the detail implements it. Inside a component, no interface is added for its own sake.
- **Each boundary says whether it is enforced or partial.** An enforced boundary is checked (separate package, import rule, test). A partial boundary relies on discipline, and is named as such.

**Components and levels in views-dhurb** (highest level first; categories from ADR-001):

1. `views_dhurb/model/`: hurdle model, sampler, configuration contract and frame boundary. This is policy. It may import numpy, pandas, scipy, xgboost, ngboost and views-frames, and nothing from this package's `manager/`.
2. `views_dhurb/manager/dhurb_manager.py`: the pipeline adapter. It is a detail, and depends on `model/` and on views-pipeline-core.
3. views-pipeline-core, and views-models (which runs the adapter): outside this repository.

**Boundaries:**

- **`model/` ↔ views-pipeline-core:** enforced. A test fails if any module under `views_dhurb/model/` imports `views_pipeline_core`.
- **`model/` ↔ `manager/`:** partial: it relies on discipline and review. The adapter calls the model's public functions only.
- **views-dhurb ↔ other model packages:** enforced by packaging. No model package depends on another, so views-dhurb imports neither views-stepshifter nor views-r2darts2.

### Dependencies without imports

A dependency exists wherever two components must agree on something for either to work, whether or not either imports the other: a literal (an error code, a status name), a field or column name, a file layout or path convention, a serialisation format. Each such agreement has one owner and one definition that the others refer to. An unowned shared convention is the most dangerous coupling, because no import graph shows it.

### Forbidden

- Policy importing a framework, database client or file-format library directly.
- Configuration logic depending on runtime artifacts.
- Two components agreeing on an unowned literal, name or format.

---

## Consequences

- **Positive:** The impact of a change can be read from the dependency direction. Details (storage, formats, frameworks) can be replaced without touching policy.
- **Negative:** An interface at each boundary crossed against the direction. Partial boundaries can still erode; naming them makes that visible but does not prevent it.

Boundary *contracts* (what must be true when data crosses) are ADR-009's. Semantic authority is ADR-003's.

---

## Backing

- Martin (2017, *Clean Architecture*, ch. 19, "Policy and Level", section "Level"): "A strict definition of 'level' is 'the distance from the inputs and outputs.'" And: "We want source code dependencies to be decoupled from data flow and coupled to level."
- Martin (2017, ch. 22, "The Dependency Rule"): "Source code dependencies must point only inward, toward higher-level policies." Section "Crossing Boundaries": when control must flow outward, the inner circle declares an interface and the outer circle implements it; "The same technique is used to cross all the boundaries in the architectures."
- Martin (2017, ch. 14, "Component Coupling"): "Allow no cycles in the component dependency graph" (Acyclic Dependencies Principle). Section "Top-Down Design": the component structure "cannot be designed from the top down"; it "evolves as the system grows and changes".
- Martin (2017, ch. 13, "Component Cohesion", the Common Closure Principle): "Gather into components those classes that change for the same reasons and at the same times. Separate into different components those classes that change at different times and for different reasons."
- Martin (2017, ch. 24, "Partial Boundaries"): a partial boundary (one deployment unit, a one-way interface, a facade) can degrade, especially if the full boundary is never needed; for the one-way kind, "nothing prevents this kind of backchannel other than the diligence and discipline of the developers and architects". Hence each boundary says whether it is enforced.
- Ousterhout (2018, *A Philosophy of Software Design*, ch. 5, §5.2): information leakage is a design decision "reflected in multiple modules", so "any change to that design decision will require changes to all of the involved modules". And: "information can be leaked even if it doesn't appear in a module's interface. Suppose two classes both have knowledge of a particular file format … if the format changes, both classes will need to be modified." This is why agreements without imports count as dependencies.
- Hohpe and Woolf (2003, *Enterprise Integration Patterns*, ch. 2, "Integration Styles"): with a Shared Database, "database changes have a considerable ripple effect through every application". With File Transfer, the applications stay decoupled as long as they "still produce the same data in the files in the same format": the format is the interface between them, and it needs an owner.

Citations checked against the source on 04-12-2026 with the library's verification step.

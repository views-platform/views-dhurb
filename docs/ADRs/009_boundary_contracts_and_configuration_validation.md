# ADR-009: Boundary Contracts and Configuration Validation

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

Systems fail most often where data or settings cross from one part to another: configuration into the run, ingested data into processing, one stage's output into the next. Hidden defaults, implicit formats and copied values make those crossings drift silently. In machine-learning systems the configuration can outgrow the code it controls and is usually tested less.

---

## Decision

### 1. Contracts at boundaries

Each **boundary** declares a contract: the shape of what crosses it, the invariants that must hold, and what happens when they do not. A boundary is where data or configuration enters the system, or where it passes between parts that change separately (ADR-002). Calls inside a component are not boundaries and need no separate contract.

Contracts are checked by tests. Where producer and consumer change separately, the consumer's expectations run as tests in the producer's suite.

If a boundary's contract cannot be stated simply, the boundary is in the wrong place.

The boundaries in views-dhurb (contracts stated in `docs/spec.md`):

- **Configuration in:** the model's declared configuration, which arrives through the pipeline adapter.
- **Data in:** the pipeline's cached input data (month × unit index, feature columns and target columns), which enters through the frame boundary.
- **Predictions out:** `dict[target, PredictionFrame]` with an N × S draw array per target, handed to views-pipeline-core and views-evaluation.
- **Artifacts:** the saved fitted models, written at training and read at evaluation and forecasting.

### 2. Validate at entry

Configuration and external input are validated **at the boundary, before any state changes and before work starts**. The run stops (ADR-003, ADR-008) if a required field is missing, a type is wrong, two values that must agree disagree, or a declared invariant is broken.

### 3. Configuration

Configuration is a versioned, inspectable artifact, validated before use. Each parameter is one of three kinds:

- **Semantic** parameters change what a result means (target, unit, scale, population, time window). They have **no defaults**: they are set explicitly and validated.
- **Tuning** parameters change speed or resource use, not meaning. A parameter is exported only when its users can choose a better value than the module; otherwise the module chooses. An exported tuning parameter may have a documented default.
- **Environment** parameters (hosts, credentials, paths) are kept apart from the application's wiring, in their own files, and supplied per deployment.

**No dead defaults.** A default that no live code path reaches is deleted. Readers take a visible default as a statement about the deployed system.

### 4. One definition

A value is declared **once** and referenced everywhere else. Copies are defects: a configuration file copied into many model or experiment folders gives one fact dozens of copies and no owner.

Redundant declarations are allowed only when **both** hold: different components produce them (for example a producer's declared output and a consumer's declared input), and a check compares them and fails loudly when they disagree.

A shared data format used by several components has one owner (ADR-002). A common format that every component translates to and from is worth its cost only when many components exchange the same data; with two, a direct translation is simpler.

---

## Consequences

- **Positive:** Bad configuration and malformed input stop the run at the door, with a message saying why. Each fact has one place to look.
- **Negative:** Schemas and validation code to write. Every semantic parameter must be set, even when "everyone knows" its value.

---

## Backing

- Sculley et al. (2014, "Machine Learning: The High-Interest Credit Card of Technical Debt", SE4ML workshop at NIPS, §4.4 "Configuration Debt"): "the number of lines of configuration can far exceed the number of lines of the code that actually does machine learning"; configurations are "less well tested"; "Assertions about configuration invariants can be critical to prevent mistakes". (The library files this paper under 2015; the stored text is the 2014 workshop paper.)
- Newman (2021, *Building Microservices*, 2nd ed., ch. 9, "Contract Tests and Consumer-Driven Contracts"): the producer runs each consumer's contract as part of its own test suite, so "we can identify a breaking change prior to our software going into production without having to use a potentially expensive end-to-end test".
- Ousterhout (2018, *A Philosophy of Software Design*, ch. 8, §8.2 "Example: configuration parameters"): "you should avoid configuration parameters as much as possible". Before exporting one, ask whether users will "be able to determine a better value than we can determine here"; for those exported, "see if you can compute reasonable defaults automatically".
- Nygard (2007, *Release It!*, ch. 14, §14.2 "Configuration Files", pp. 244–245): "Whenever possible, keep production configuration properties separate from the basic wiring and plumbing of the application. They should be in separate files so the administrators do not accidentally edit internals."
- Ousterhout (2018, ch. 16, §16.4): "try to document each design decision exactly once"; and ch. 5, §5.2: a decision "reflected in multiple modules" means "any change to that design decision will require changes to all of the involved modules". This is the case against copied values.
- Hohpe and Woolf (2003, *Enterprise Integration Patterns*, ch. 8, "Canonical Data Model"): "design a Canonical Data Model that is independent from any specific application. Require each application to produce and consume messages in this common format." They note its cost: each message is translated twice, and with only two applications it needs more translators than a direct translation. It pays off as applications are added.
- No source in the library covers dead defaults or the rule that semantic parameters have no default. Both rest on experience.

Citations checked against the source on 04-12-2026 with the library's verification step.

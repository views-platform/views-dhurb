# ADR-003: Authority of Declarations Over Inference

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

The same concept often exists in several representations: raw and transformed data, configuration and artifact metadata, intended and observed behaviour. When they diverge, code tends to guess what was meant, from a name, a shape or a default. Guessing produces silent errors and results no one can reproduce or explain.

---

## Decision

**Meaning is declared, not inferred, across component boundaries.**

- When a concept has several representations, **one is designated the source of record**; the others are derived from it and lose any disagreement with it.
- **Declarations beat conventions.** A component reads what a value means (its unit, scale, version, format) from a declaration that travels with it, not from its name, position or shape.
- Inference is allowed **inside** a component's own logic, never about another component's intent.

### Fail loud on ambiguity

When decision-relevant meaning is missing, ambiguous or contradictory, the system **stops with an error that names what is missing and where**. Warning and continuing, falling back to a default, or best-effort inference is forbidden for such meaning, in every environment. The check happens as early as possible: before work starts, not halfway through.

This targets *decision-relevant* meaning. It is not a reason to turn every edge case into an error. Where the caller does not need to know about a condition, an interface that makes the condition impossible, or no longer an error, is preferred over raising.

### Known-stale artifacts

A configuration or artifact known to be stale or invalid **refuses to load**. A warning in a comment, docstring or log does not stop it being used.

### Examples of forbidden behaviour

- Inferring whether a target is a raw count or log-transformed from its name (for example an `lr_` or `ln_` prefix); the scale is declared.
- Inferring the spatial level (cm or pgm) from the name of an index column; the level is declared in configuration.
- Treating a prediction as point or distributional from the number of sample columns, when the configuration says otherwise.
- Continuing after a warning when required meaning is unknown.
- Loading a saved model whose stored configuration (targets, steps, sample count, level) disagrees with the run's declared configuration, protected only by a comment.

---

## Consequences

- **Positive:** Disagreements between representations surface as errors instead of drifting silently. Results can be explained from declarations.
- **Negative:** More explicit configuration and metadata. Errors surface earlier and more often, which is the intent.

What exists is ADR-001's; who may depend on whom is ADR-002's; how failures are reported is ADR-008's.

---

## Backing

- Kleppmann (2017, *Designing Data-Intensive Applications*, Part III introduction, "Systems of Record and Derived Data"): the system of record "holds the authoritative version of your data", and "If there is any discrepancy between another system and the system of record, then the value in the system of record is (by definition) the correct one."
- Hohpe and Woolf (2003, *Enterprise Integration Patterns*, ch. 5, "Format Indicator"): "Design a data format that includes a Format Indicator, so that the message specifies what format it is using", so that a receiver expecting several formats "knows which one a message is using". The book's forms are a version number, a reference to a format document, or the schema itself. This is "declarations beat conventions" for data.
- Nygard (2007, *Release It!*, ch. 5, §5.5 "Fail Fast", p. 131): "If the system can determine in advance that it will fail at an operation, it's always better to fail fast." And (p. 133): "Do basic user input validation even before you reserve resources."
- Ousterhout (2018, *A Philosophy of Software Design*, ch. 10, §10.3): "define errors out of existence", by redefining an operation so the condition is no longer an error. He limits it (§10.10, "Taking it too far"): this "only makes sense if the exception information isn't needed outside the module". Decision-relevant ambiguity is information the caller needs, so it is raised; other edge cases may be defined away.
- Hohpe and Woolf (2003, ch. 5, "Message Expiration"): a message carries an expiration, and consumers "will ignore an expired message"; most systems move it to a dead letter channel instead of discarding it. Refusing to load a known-stale artifact is the same rule applied to files. This is an analogy: the pattern is about messages in transit.

Citations checked against the source on 04-12-2026 with the library's verification step.

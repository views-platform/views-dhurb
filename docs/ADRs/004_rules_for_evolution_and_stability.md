# ADR-004: Rules for Evolution and Stability

**Status:** Deferred
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

ADRs 001–003 and 005–009 define what exists, how it may depend, who owns meaning, and what must be checked. They do not define how the system may change over time: which parts must stay stable, what counts as a breaking change, and when compatibility is promised. Those choices are costly to reverse once someone depends on the system, and premature while nobody does.

---

## Decision

**No decision is made yet.** Rules for stability, breaking changes and compatibility are deferred. This ADR holds the place so that no rule appears unnoticed, and so that the question is asked when it becomes real.

Until then, a breaking change is a judgement call made in review, and ADR-001 categories may note how often they are expected to change, as information only.

### Trigger conditions

Revisit, and supersede this ADR with a real decision, when any of these becomes true:

- Another system or person depends on this repository's outputs or interfaces.
- Reproducing results across time becomes a requirement.
- Breaking changes start to cost coordination or migration work.
- Two versions of the same concept must be supported at once.
- Contributors are unsure what is safe to change.

A trigger list nobody checks is an omission, not a deferral. The maintainers check it at a review that already happens (a release, a periodic review) and add a dated line below, also when the answer is "still deferred".

### Review log

- 2026-12-04: trigger conditions checked at repository creation; none met (no code, no consumers yet); remains deferred.

---

## Consequences

- **Positive:** No guarantees that would be ignored or block exploration. The absence of rules is visible, not accidental.
- **Negative:** Breaking changes depend on judgement until a trigger fires.

---

## Backing

The sources below are not backing for the deferral; they are the starting points for the decision that replaces it.

- Newman (2021, *Building Microservices*, 2nd ed., ch. 5, "Managing Breaking Changes"): first try to avoid the breaking change. If it cannot be avoided, "Emulate the Old Interface": deploy a version that "exposes both the old and new versions of the endpoint", and "Once all the consumers are no longer using the old endpoint, you can remove it" (expand and contract). He discourages running whole old and new versions side by side, except briefly: "I am not a fan of this idea."
- Kleppmann (2017, *Designing Data-Intensive Applications*, ch. 4, "The Merits of Schemas", p. 127): "Keeping a database of schemas allows you to check forward and backward compatibility of schema changes, before anything is deployed."
- Hohpe and Woolf (2003, *Enterprise Integration Patterns*, ch. 5, "Format Indicator"): a version number or format reference in the data lets old and new formats coexist while consumers move over.
- No source in the library covers when to defer an architectural decision. The deferral rests on this project's judgement.

Citations checked against the source on 04-12-2026 with the library's verification step.

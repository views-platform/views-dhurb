# ADR-000: Use of Architecture Decision Records

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

Decisions that shape a codebase are obvious to the people who make them and opaque a year later. Without a record of *why*, settled questions are argued again, choices are reversed by accident, and the reasons leave with the people who held them.

---

## Decision

Significant decisions are recorded as **Architecture Decision Records (ADRs)**: short Markdown files under `docs/ADRs/`, numbered in order, following `ADRs/adr_template.md`.

**Write an ADR** when a decision constrains later design, sets a data layout or interface, accepts a known cost, rejects a reasonable alternative, or is likely to be questioned. **Do not** write one for routine refactors, local implementation details or experiments that stay experiments.

An ADR records one decision: its context, the decision, the consequences, and the literature that backs it. It is not a design document, a tutorial or a roadmap.

### Backing

Every ADR ends with a **Backing** section that cites the sources supporting the decision, by chapter and section, each checked against the source text before it is written. Where no source supports a decision, the section says so. Where a source argues against it, the section names the source and says why this project differs. An ADR's authority comes from its reasons, and a citation that says something else than the ADR claims is worse than none.

### Status and compliance

Status says whether the decision is in force:

- **Proposed**: under consideration.
- **Accepted**: in force.
- **Deferred**: recognised as architectural, but postponed on purpose; the ADR lists the conditions that will trigger it. A deferral has this status, not Accepted.
- **Superseded**: replaced by a newer ADR, which it names.
- **Deprecated**: no longer to be followed, and not replaced.

Decisions are never deleted. A changed decision is superseded.

An Accepted ADR may describe how the code *should* be before it is. An optional header line records that, and is removed once the code follows the decision:

```
**Compliance:** Aspirational. As of YYYY-MM-DD the code does not yet follow this decision.
```

### ADRs and code

- Each decision is documented **once**, in its ADR. Code governed by a decision that spans several modules carries a one-line pointer (`See ADR-NNN`) where no obvious place in the code can hold the explanation.
- An ADR says how the system **should** be. It is never evidence of how the system **is**. When code and an ADR disagree, someone reads the code first, records what it does in the ADR as a dated note, and only then decides which one changes.

---

## Consequences

- **Positive:** Fewer repeated debates. The reasons survive turnover. Disagreement has a place to go.
- **Negative:** Writing and keeping ADRs takes time, and an ADR that drifts from the code misleads. The rule that code is read before an ADR is trusted is the guard against that.

---

## Backing

- Ousterhout (2018, *A Philosophy of Software Design*, ch. 12, §12.5): documentation captures "information that was in the mind of the designer but couldn't be represented in the code", including the rationale for design decisions (§12.1); "without documentation, future developers will have to rederive or guess at the developer's original knowledge".
- Ousterhout (2018, ch. 16, §16.4): "If documentation is duplicated, it is more difficult for developers to find and update all of the relevant copies. Instead, try to document each design decision exactly once." This is why each decision lives in one ADR.
- Ousterhout (2018, ch. 13, §13.7) prefers to document a cross-module decision in an obvious central place in the code. Where there is none, he describes an approach he is "experimenting with": one central design-notes file, with short comments in the code pointing to it. He names its cost: the text is "not near any of the pieces of code that depend on it". ADRs with `See ADR-NNN` pointers are that approach.
- No source in the library describes ADRs as a practice. Nygard's 2011 post "Documenting Architecture Decisions", which introduced them, is not in the library.
- No source in the library supports the rule that code is read before an ADR is trusted. It rests on experience: reasoning from a document instead of the code produces conclusions that are confident, consistent and wrong.

Citations checked against the source on 04-12-2026 with the library's verification step.

# ADR-007: Silicon-Based Agents as Untrusted Contributors

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

This repository may be changed with the help of silicon-based agents: language models, coding assistants, automated refactoring tools. Their output is locally plausible and can be globally wrong. They can invent or merge meanings silently, truncate work in ways that still look valid, and state a guess with the same confidence as a checked fact. None of this is easy to detect afterwards.

---

## Decision

**Silicon-based agents are untrusted contributors.** They may propose and apply changes only under the Silicon-Based Agent Protocol (`contributor_protocols/silicon_based_agents.md`), and never as an authority on intent, meaning or architecture.

- Their changes follow every rule that binds carbon-based contributors (ADRs 001–003, 005, 006, 008, 009), and are reviewed with more scrutiny, not less.
- A carbon-based contributor who merges the change is responsible for it. "The agent wrote it" is not a defence, and neither is "no one reviewed it".
- Read-only tools that do not change the repository are out of scope. Carbon-based contributors follow `contributor_protocols/carbon_based_agents.md`.

### Provenance of claims

Every factual claim an agent writes into a document, code comment or change description says how it was established:

- **Checked:** verified against the code or data in the agent's current session.
- **Read:** taken from a document, with its location. Documentation, including ADRs, is not evidence of what the code does (ADR-000).
- **Estimated:** cannot be checked, and is stated as an estimate.

An unlabelled claim is treated as unverified. This makes "untrusted" checkable by a reader, and targets the commonest failure: reasoning from documents, defaults or names instead of reading the code.

---

## Consequences

- **Positive:** Automation cannot quietly erode the architecture. Responsibility stays with a person.
- **Negative:** Less agent autonomy and more review work than unrestricted use.

How agents are constrained in practice is the protocol's job, which can change as tools change. This ADR only settles that they are.

---

## Backing

- Gu et al. (2025, "Large Language Models Are Effective Human Annotation Assistants, But Not Good Independent Annotators", §4.1, p. 4, Table 5): when coding variables for the Global Terrorism Database, most models tested filled in a false value where the source did not contain the variable, instead of marking it "Not Available"; "precision hovers around 0.5 and recall sits around 0.25, showing strong hallucination." The authors conclude, mainly from a different task (grouping reports into events), that the models are useful assistants but not good independent annotators. This is evidence from annotation, not from code.
- No source in the library studies coding agents' errors, or how to review their changes. The rest of this decision rests on experience.

Citations checked against the source on 04-12-2026 with the library's verification step.

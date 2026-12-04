# ADR-006: Intent Contracts for Non-Trivial Classes and Interfaces

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

Classes accumulate responsibilities and assumptions that only their author knows. Tests record what a class does today, not what it is meant to do, so a change that breaks its intent can pass every test. Callers need to know things the signature cannot say.

---

## Decision

**Every non-trivial class or interface has an intent contract**: a short statement of what it is for and what it promises. "Interface" includes public module functions, command-line entry points, HTTP routes and configuration files that other components read.

A class or interface is **non-trivial** when a caller could misuse it, or a maintainer could break it, without the contract. Typical signs: it encodes domain or decision-relevant logic, holds state across calls, enforces an invariant, or sits on a boundary between subsystems. If a caller could not misuse it, it needs no contract. Splitting a class to avoid this obligation is not acceptable: many small classes cost more than one deep one.

### Contents

- **Purpose:** what it is for.
- **Non-goals:** what it explicitly does not do.
- **Assumptions:** what must be true of its inputs.
- **Guarantees:** what it promises in return.
- **Failure behaviour:** how it fails when an assumption is broken.
- **What a caller must know that the signature does not say.**

### Where it lives

The contract lives **once**. By default it is the interface comment (docstring) of the class or function. A separate contract file (a CIC, see `CICs/`) is used only when the contract needs more than an interface comment can hold; the docstring then points to it and does not repeat it.

Write the contract before the implementation where possible. If it is hard to state simply, look at the design before the prose.

### Enforcement

Tests check the declared guarantees. A change that contradicts the contract is a bug, not a refactor; a change of intent updates the contract in the same change. This is enforced in review.

---

## Consequences

- **Positive:** Intent survives changes of author. Reviews have something to check a change against.
- **Negative:** Thought and writing up front. A contract that is not kept current misleads; one copy, next to the code, is the guard.

---

## Backing

- Ousterhout (2018, *A Philosophy of Software Design*, ch. 4, §4.2): an interface has formal parts, such as the signature, and informal parts that "can only be described using comments"; "For most interfaces the informal aspects are larger and more complex than the formal aspects."
- Ousterhout (2018, ch. 13, §13.5): "Interface comments provide information that someone needs to know in order to use a class or method; they define the abstraction." This is why the interface comment is the contract's default home.
- Ousterhout (2018, ch. 16, §16.4): "try to document each design decision exactly once". Hence one copy, not a docstring and a CIC that say the same.
- Ousterhout (2018, ch. 4, §4.6, "Classitis"): "Small classes don't contribute much functionality, so there have to be a lot of them, each with its own interface. These interfaces accumulate to create tremendous complexity at the system level."
- Ousterhout (2018, ch. 15): write the comments first, before the implementation (§15.2); "If a method or variable requires a long comment, it is a red flag that you don't have a good abstraction" (§15.3). He states it for methods and variables, as a warning sign rather than a proof.
- No source in the library covers design by contract as such (Meyer is not in the library).

Citations checked against the source on 04-12-2026 with the library's verification step.

# ADR-005: Testing as Mandatory Critical Infrastructure

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

This repository's outputs may inform decisions, feed other systems, or be read by people under pressure. Its failures are not only crashes: meaning can drift silently, outputs can be misread, and code can work on clean inputs and break on real ones. Tests are the main way the other ADRs are enforced, so a test that cannot fail is a rule that is not enforced.

---

## Decision

- **Behaviour that matters is not merged without tests.** Every refusal and every known failure mode has a test, not only the expected path.
- **A known failure mode that is not yet tested is tracked** (in the risk register or an issue), not left implicit.
- **At least one end-to-end test** runs the main workflow from its real entry point to its final output on small inputs.
- **The default suite can pass.** Tests written to fail (a weakness not yet fixed, a feature not yet built) live in a separate suite or are marked as expected failures. When such a test starts passing it moves to the default suite, and it can move back if the requirement changes.

### Three stances

Each test is written from one of three stances, which say **why** it exists (not at what level it runs):

- 🟩 **Green, the happy path:** the component does what it promises on the normal path. Each requirement has at least one, and it is written first.
- 🟫 **Beige, the edge cases:** the variations a normal user or normal data will produce: boundaries, empty and missing values, the other valid paths, and the inputs that must be refused, with the refusal and its message checked. This includes what a well-meaning user will really do, such as reading an output without its units.
- 🟥 **Red, the red team:** tries to break the component: malformed or hostile input, violated assumptions, generated input (fuzzing, property-based tests), and comparison against a reference implementation where one exists. The adversary need not be a person: a corrupt file, a changed configuration or a failing dependency counts.

A stance that applies to a component is not replaced by more tests from another stance.

### Testing the tests

A passing test shows only that the test and the code agree. These checks show that a test can fail:

- **See each new test fail first.** Run it before the code that makes it pass, or with that code removed. A test that passes either way checks nothing.
- **Plant faults.** In review, change a condition in the new code to `true` or `false`, or delete a line. If no test fails, a case is missing.
- **Mutation testing** automates this on the modules whose output decides something. Run it on changed code, not as a score for the whole codebase. A surviving mutant is either a missing test or is justified in writing.

In views-dhurb the modules whose output decides something are the sampler, the hurdle model, the configuration contract and the frame boundary (ADR-001). Mutation testing runs on their changed code.

---

## Consequences

- **Positive:** Failure modes are found by tests rather than users. The stance of a test says what it protects. A green suite means more than "the tests ran".
- **Negative:** More tests to write and keep. Mutation testing is slow and produces some mutants that change nothing observable, which a person must recognise and dismiss. The three stances are this template's own grouping and cost review time to apply.

---

## Backing

**The three stances**
- Humble and Farley (2010, *Continuous Delivery*, ch. 4, "Business-Facing Tests That Support the Development Process", pp. 85–86): each requirement has one canonical "happy path"; variations that are distinct use cases are "alternate paths", and those that should cause errors are "sad paths"; equivalence partitioning and boundary value analysis reduce them to a testable set. Green is their happy path; beige is their alternate and sad paths.
- Humble and Farley (2010, ch. 4, p. 88): "Every story or requirement should have at least one automated happy path acceptance test", and it should be "the first target for automation".
- Crispin and Gregory (2009, *Agile Testing*, ch. 6, "The Agile Testing Quadrants", p. 97): Brian Marick's quadrants divide tests by purpose, "tests that support the team and tests that critique the product", and by audience, business-facing or technology-facing. This is the established division of tests by purpose. The three stances are a different cut: by how hard the test pushes, from the promised path to deliberate attack.
- Crispin and Gregory (2009, ch. 6, "Quadrant 3", pp. 102–103): tests that critique the product "try to emulate the way a real user would work the application", and exploratory testing is where "many of the most serious bugs are usually found". This backs the realistic-user part of beige; such tests are often manual.
- Ames and Ivančić (2020, ch. 13 "Testing Code" in Adkins et al., *Building Secure and Reliable Systems*, "Fuzz Testing", pp. 280–281): fuzzing generates large numbers of inputs and finds cases "that engineers may not have considered"; an input that finds a bug becomes a unit test; a fuzzer can compare two implementations and report any differing output.
- Adkins and Huska (2020, ch. 2 "Understanding Adversaries" in Adkins et al., introduction, pp. 15–16): "In the reliability context, adversaries usually operate with benign intent and take abstract form", such as hardware failures or configuration changes; in security they are human. This is why the red team includes adversaries that are not people.

**Testing the tests**
- Beck (2002, *Test-Driven Development: By Example*, ch. 1): the cycle is "1. Add a little test. 2. Run all tests and fail. 3. Make a little change. 4. Run the tests and succeed."
- Meszaros (2007, *xUnit Test Patterns*, ch. 17, "Production Bugs", Cause: Neverfail Test, p. 274): a test that "won't fail even when the code to implement the functionality doesn't exist" is of little use; causes include badly written assertions and failures in another thread that the test runner never sees.
- Ames and Ivančić (2020, ch. 13, "When to Write Unit Tests", p. 273): "If a reviewer can replace a statement like `if (condition_1 || condition_2)` with `if (false)` or `if (true)` in the new code, and none of the new tests fail, then the test may have overlooked important test cases."
- Jia and Harman (2009, "An Analysis and Survey of the Development of Mutation Testing", sec. I and II): faults are "deliberately seeded into the original program, by a simple syntactic change"; the mutation score (killed mutants over non-equivalent mutants) measures a test set's ability to detect faults. Its costs are computing time and human effort, and equivalent mutants cannot be detected automatically because program equivalence is undecidable.
- Petrović and Ivanković (2018, "State of Mutation Testing at Google", sec. 2.2 and 3): a codebase-wide mutation score was too expensive and could not be surfaced "in an actionable way", so Google mutates only covered, changed lines and shows surviving mutants in code review. It also notes that "coverage alone might be misleading" when covered statements are not asserted on (sec. 1).

**Other decisions**
- Freeman and Pryce (2010, *Growing Object-Oriented Software, Guided by Tests*, ch. 1, pp. 8 and 11): "unit tests don't give us enough confidence that the system as a whole works"; an acceptance test should "exercise the system end-to-end".
- Freeman and Pryce (2010, ch. 5, p. 40): acceptance tests for completed features "should always pass"; new ones "will not pass until a feature is ready".
- Meszaros (2007, ch. 17, "Production Bugs", p. 268): bugs reach production through, among others, Untested Code, Untested Requirements and Infrequently Run Tests.
- No source in the library describes error seeding by that name (Mills 1972) or property-based testing.

Citations checked against the source on 04-12-2026 with the library's verification step.

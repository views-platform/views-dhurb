# ADR-008: Observability and Explicit Failure

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

In pipelines and long-running services, a failure that is swallowed, downgraded to a warning or left hanging does more damage than one that stops the run: downstream steps continue on bad state, and the cause is gone by the time anyone looks. A stack trace on a screen nobody watches is not a record.

---

## Decision

**A structural failure is raised explicitly and recorded where someone will read it.** Structural failures are broken invariants, failed validation, inconsistent configuration, ambiguous meaning (ADR-003) and orchestration breakdowns.

### Raise

- Broken invariants raise. They are not downgraded to warnings, swallowed, or hidden by a fallback.
- Input that cannot be processed is refused and, where the system keeps such inputs, set aside where it can be inspected; it is not dropped silently.

### Record

- A program that logs records a structural failure at `ERROR` (system-wide failures at `CRITICAL`) **before or at the point where it is raised**, once, with the context needed to diagnose it. Layers that catch and re-raise add context to the exception instead of logging it again.
- `ERROR` and above are kept for failures that need someone to act. Logging is a feature designed for the people who read it, not a by-product.
- A command-line tool run by the person who reads its output may meet "recorded" with a clear error message and a non-zero exit status, unless someone needs a log.

### Time out

Every call that can block (network, database, subprocess, a resource pool, polling for a result) has an explicit timeout. When it expires, the failure is raised and recorded like any other.

This ADR does not prescribe a logging library, format or retention.

---

## Consequences

- **Positive:** Failures surface where they happen, with their cause. Fail-loud (ADR-003) holds at run time.
- **Negative:** Some error-handling code, and the discipline to log each failure once.

---

## Backing

- Ousterhout (2018, *A Philosophy of Software Design*, ch. 10, §10.1, note 1): "A recent study found that more than 90% of catastrophic failures in distributed data-intensive systems were caused by incorrect error handling" (citing Yuan et al. 2014, which is not in the library).
- Nygard (2007, *Release It!*, ch. 5, §5.1 "Use Timeouts", pp. 111–114): "any resource pool that blocks threads must have a timeout to ensure threads are eventually unblocked whether resources become available or not". He applies this within a single application too, not only to remote calls.
- Nygard (2007, ch. 17, §17.4 "Logging", pp. 277–278): "Logging should be aimed at production operations rather than development or testing. One consequence is that anything logged at level 'ERROR' or 'SEVERE' should be something that requires action on the part of operations."
- Freeman and Pryce (2010, *Growing Object-Oriented Software, Guided by Tests*, ch. 20, "Logging Is a Feature", pp. 233–234): support logging (errors and information for operators) is "part of the user interface of the application" and "should be test-driven from somebody's requirements"; diagnostic logging is infrastructure for programmers. The authors call this a "more contentious" example. The command-line exception follows from it: logging is driven by who reads it.
- Hohpe and Woolf (2003, *Enterprise Integration Patterns*, ch. 4, "Invalid Message Channel"): "The receiver should move the improper message to an Invalid Message Channel"; throwing it away instead "would tend to hide messaging problems". This is the pattern for setting refused input aside.
- No source in the library supports "log once, where first raised" directly. It rests on experience: one failure logged at every layer looks like many.

Citations checked against the source on 04-12-2026 with the library's verification step.

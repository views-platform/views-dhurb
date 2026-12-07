# Intent Contract: <ClassName or interface>

**Code:** `<path/to/file>` · **Docstring points here:** yes
**Governed by:** ADR-006

Use this file only when the contract does not fit in the docstring (see `README.md`). Leave out any section that would be empty.

## Purpose
What it is for, in one or two sentences.

## Non-goals
What it does not do, though a reader might assume it does.

## Assumptions
What must be true of its inputs and of the state it is called in.

## Guarantees
What it promises when the assumptions hold. Each guarantee is something a test can check (ADR-005).

## Failure behaviour
How it fails when an assumption is broken: which error, raised where, logged how (ADR-008).

## What a caller must know
What the signature does not say: ordering, side effects, units, cost.

## Known deviations
Where the code does not yet do what this contract says, and where that is tracked (risk register or issue). Remove the section when there are none.

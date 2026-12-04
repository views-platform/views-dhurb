# Intent Contracts

ADR-006 defines intent contracts: what a non-trivial class or interface is for and what it promises. Read ADR-006 for when one is needed and what it contains.

## Where a contract lives

**Once.** By default, in the docstring (interface comment) of the class or function. This folder holds a contract only when it needs more than a docstring can hold, for example several examples of misuse or a long list of failure modes. The docstring then points to the file and does not repeat it.

A docstring contract uses the headings of ADR-006, leaving out any that would be empty:

```
Purpose:      what it is for.
Non-goals:    what it does not do.
Assumptions:  what must be true of its inputs.
Guarantees:   what it promises in return.
Failure:      how it fails when an assumption is broken.
Caller note:  what a caller must know that the signature does not say.
```

## Contracts in this folder

None yet: there is no code. Contracts will live in docstrings unless one does not fit. The likely first contracts are for the sampler, the hurdle model and the pipeline adapter (ADR-001).

`validate_docs.sh` checks that each listed file exists.

## If a class changes meaning

The contract changes in the same commit. A change that contradicts the contract without changing it is a bug (ADR-006).

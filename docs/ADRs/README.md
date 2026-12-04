# ADRs: Index and Governance Map

Architecture Decision Records (ADRs) record why the system is the way it is (ADR-000). They come in two kinds:

1. **Constitutional ADRs (000–009):** rules that apply across the whole system. Each ends with a Backing section citing the literature that supports it, checked against the source.
2. **Project-specific ADRs (010+):** decisions about one domain, implementation or feature. They must comply with the constitutional ADRs.

---

## Constitutional ADRs

| ADR | Title | Decides |
|---|---|---|
| 000 | Use of ADRs | How decisions are recorded, backed and kept current |
| 001 | Ontology of the Repository | What kinds of thing exist, and what each owns |
| 002 | Topology and Dependency Rules | Who may depend on whom |
| 003 | Authority of Declarations Over Inference | Who owns meaning; fail loud on ambiguity |
| 004 | Rules for Evolution and Stability | Deferred: how the system may change over time |
| 005 | Testing as Mandatory Critical Infrastructure | What must be tested; happy path, edge case and red team stances; testing the tests |
| 006 | Intent Contracts for Non-Trivial Classes and Interfaces | What a caller must be told, and where |
| 007 | Silicon-Based Agents as Untrusted Contributors | Limits on automated changes |
| 008 | Observability and Explicit Failure | How failures are raised, recorded and timed out |
| 009 | Boundary Contracts and Configuration Validation | What is checked where data and settings cross |

---

## Recommended adoption order

1. **Foundation:** 000 (the practice), 003 (fail loud), 008 (failure handling). These carry the most weight; start here.
2. **Structure:** 001 (ontology), 002 (topology).
3. **Testing and intent:** 005, 006.
4. **Boundaries and automation:** 007, 009.

ADR-004 is adopted with status Deferred and revisited when its trigger conditions are met.

Adopt only what the project needs. A small project may need 000, 003, 005 and 008 and nothing else; an ADR that nobody needs is text someone must read for no return.

---

## Project-specific ADRs (views-dhurb)

| ADR | Title | Decides |
|---|---|---|
| 010 | Technical Risk Register | Where known risks are tracked, and that the register is not tracked by git |

Create further ADRs numbered 011+ as architectural decisions arise. The model itself is specified in `docs/spec.md`, not in ADRs.

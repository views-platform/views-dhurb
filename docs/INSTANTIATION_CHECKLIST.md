# Instantiation Checklist

Use this checklist when bootstrapping a new project from base_docs templates.

---

## Before You Start

- [x] Decide which adoption phase you're targeting (see `ADRs/README.md` — Recommended Adoption Order)
- [x] Identify your project's ontological categories (data types, models, configs, artifacts, etc.)

---

## ADR Adaptation

### All adopted ADRs
- [x] Update Status from `--template--` to `Proposed` or `Accepted` (ADR-004: `Deferred`)
- [ ] Where the code does not yet follow an Accepted ADR, add a dated `**Compliance:** Aspirational ...` line (see ADR-000)
- [x] Fill in Date, Deciders, Consulted, Informed fields

### Per-ADR adaptation notes
- [x] **ADR-000:** Update the `ADRs/` path reference if your project uses a different location
- [x] **ADR-001:** Define your project's ontological categories and what each owns alone
- [x] **ADR-002:** Define your project's layering and forbidden dependency patterns
- [x] **ADR-003:** Adapt forbidden behavior examples to your domain
- [x] **ADR-004:** Keep the Review Log; add a dated line each time the trigger conditions are checked
- [x] **ADR-005:** Name the modules whose output decides something; mutation testing runs on their changed code. Decide whether the three stances are worth applying here (they are this template's own grouping; see its Backing)
- [ ] **ADR-006:** Decide which classes and interfaces a caller could misuse; their contracts live in docstrings unless they need a CIC file
- [x] **ADR-007:** Verify contributor protocol paths match your project structure
- [x] **ADR-009:** Adapt boundary examples to your project's boundaries

---

## CICs

- [x] In `CICs/README.md`, list the contract files, or write that all contracts are in docstrings
- [ ] Write each intent contract once: in the docstring by default, in a `CICs/` file (from `cic_template.md`) only when it does not fit

---

## Contributor Protocols

- [x] Review and adapt `contributor_protocols/silicon_based_agents.md` for your tooling
- [x] Review and adapt `contributor_protocols/carbon_based_agents.md` for your team
- [x] Adapt or remove `contributor_protocols/hardened_protocol_template.md` (domain-specific)

---

## Standards

- [x] Review `standards/logging_and_observability_standard.md` — adapt scope expectations to your domain
- [x] Review `standards/physical_architecture_standard.md` — adapt directory ontology to your project

---

## Final Verification

- [x] No files still have Status `--template--` (unless intentionally deferred like ADR-004)
- [x] No phantom references to non-existent files
- [x] All cross-ADR references resolve correctly
- [x] Run `validate_docs.sh` to check internal consistency


---

Instantiated for views-dhurb on 2026-12-04 from base_docs at brain commit db0f9d0, with the CICs folder updated to 9c1ef38 (docstring-first) (init-base-docs skill at skills commit 448db11). Open: ADR-006 contracts and CICs (no classes yet); the Compliance line for ADRs that the code does not yet follow is not needed while there is no code.

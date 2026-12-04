# ADR-010: Technical Risk Register

**Status:** Accepted
**Date:** 2026-12-04
**Deciders:** Simon Polichinel von der Maase (maintainer)

---

## Context

Known risks that are not fixed at once (a guard that is missing, a coupling that is accepted, a disagreement about design) get lost when they live only in review threads or in someone's memory. ADR-005 requires a known failure mode that is not yet tested to be tracked; it needs one place to be tracked in.

---

## Decision

- The technical risk register is `reports/technical_risk_register.md`. Concerns are `C-xx`, disagreements `D-xx`. Each concern has a tier (1 Critical to 4 Low), a source, a trigger (the specific future action that makes it acute) and a location.
- Concerns are added with the `register-risk` skill, which deduplicates against existing entries, and curated with the `review-rr` skill.
- IDs are permanent. A resolved concern moves to the Resolved section with a date and a summary; it is never deleted.
- The register is **not tracked by git**: `reports/` is in `.gitignore`, and the register is never force-added. This follows the maintainer's practice in views-stepshifter. A concern that must be visible to others is also filed as a GitHub issue, and the register entry links to it.

---

## Alternatives considered

- **GitHub issues only.** Not chosen: issues have no tiers or triggers, and are not reviewed as a whole. Issues remain the public channel for concerns others must see.
- **A tracked register.** Not chosen, by the maintainer's practice in the sibling repository. Reconsider if more than one person maintains the package.

---

## Consequences

- **Positive:** Known risks have one place, a severity and a trigger. Untested failure modes (ADR-005) have somewhere to go.
- **Negative:** An untracked register exists on one machine only, and is lost if that copy is. Entries that matter beyond the maintainer must also be GitHub issues.

---

## Backing

- No source in the library covers technical risk registers. The decision rests on the maintainer's practice across the views-platform repositories.

Citations checked against the source on 2026-12-04 with the library's verification step (no citations to check).

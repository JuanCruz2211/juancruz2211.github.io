---
name: architecture-adr
description: "Trigger: module boundary, API contract, error handling, ADR, architecture decision. Enforce decoupled layers and record ADRs."
license: Apache-2.0
metadata:
  author: "super-proyecto"
  version: "1.0"
---

## Activation Contract

Load this skill when adding or refactoring modules, changing public `contracts/`, defining domain errors, or making cross-cutting architectural decisions.

## Hard Rules

- Enforce strict inward dependencies: `adapters/` -> `core/` -> `contracts/`. `core/` MUST NOT import adapters, I/O drivers, env vars, or web/CLI frameworks.
- Validate all untrusted inputs at `contracts/` or `adapters/` boundaries; never propagate raw `dict` or `any` inside `core/`.
- Use deterministic typed errors (`DomainError` with stable `ErrorCode`); never swallow exceptions or return ambiguous `None`/`null` for failures.
- Keep module slices disjoint across files so parallel `/swarm` worktrees never collide on shared barrel files.
- Record non-trivial architecture or contract changes in `docs/adr/NNNN-slug.md`.

## Decision Gates

| Change Scope | Required Action |
|---|---|
| Internal refactor inside one module | Preserve existing `contracts/`; no new ADR needed |
| New error code or public schema change | Update `contracts/` + mirror unit tests in `tests/` |
| New dependency, cross-layer rule, or workflow change | Create `docs/adr/NNNN-slug.md` from template |

## Execution Steps

1. Inspect `contracts/` and existing module boundaries before writing code.
2. Define or update typed contracts and deterministic `ErrorCode` values first.
3. Implement pure logic in `core/` and I/O translation in `adapters/`.
4. When recording an architectural decision, copy [assets/adr-template.md](assets/adr-template.md) to `docs/adr/NNNN-slug.md` and document rejected alternatives and skill feedback rules.
5. Run `python scripts/verify.py` to confirm contracts and boundaries pass.

## Output Contract

Return:
- Affected layers (`contracts/`, `core/`, `adapters/`).
- Public contract or `ErrorCode` additions.
- Path to created/updated ADR file (if applicable).

## References

- [assets/adr-template.md](assets/adr-template.md) — Standard ADR format for `docs/adr/`.
- `docs/adr/0001-architecture-and-agent-workflow.md` — Initial architecture and Discovery Loop rules.

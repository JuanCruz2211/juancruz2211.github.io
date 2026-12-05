---
name: release-gate
description: "Trigger: release, deploy, merge, PR check, E2E, rollback, observability. Run verifiable pre-release gate checks."
license: Apache-2.0
metadata:
  author: "juancruz2211.github.io"
  version: "2.0"
---

## Activation Contract

Load this skill before merging to `main`, pushing to GitHub Pages, or approving a release.

## Hard Rules

- NEVER approve a release unless `python scripts/verify.py` completes with `VERDICT: PASS` in `< 15s`.
- NEVER trigger an external deploy or destructive operation without explicit user confirmation.
- Every UI-facing change MUST pass headless desktop (`1440x900`) and mobile (`390x844`) browser verification (`0` uncaught JS exceptions, `0` console errors, `0` local network failures, `0` horizontal overflow).
- When verifying `loading="lazy"` images in headless browser E2E, scroll each image into view (`scrollIntoView`) and await `load` before asserting `complete && naturalWidth > 0`.
- When running headless Chrome on Windows with `--user-data-dir`, terminate and `wait()` the browser process BEFORE cleaning up the temp directory and use `ignore_cleanup_errors=True` so locked `No_Vary_Search` cache files do not raise `PermissionError`.
- In GitHub Actions bash steps, capture the browser path with `CHROME_PATH="$(command -v ...)"` before invoking `"$CHROME_PATH" --version`; never invoke flags directly after a subshell `(command -v ...)` which causes bash syntax exit 2.
- Headless Chrome in Linux CI (`ubuntu-latest`) MUST pass `--disable-dev-shm-usage`, `--disable-setuid-sandbox`, and clean-startup flags (`--no-first-run`, `--no-default-browser-check`), and capture `stderr` for both `DevTools listening on ws://...` endpoint fallback and failure diagnostics rather than sending `stderr` to `DEVNULL`.
- Every structural bug, SEO/SSR regression, or asset issue caught during release gating MUST update the relevant `SKILL.md` before sign-off.

## Decision Gates

| Surface / Condition | Required Gate |
|---|---|
| Static HTML/CSS/JS & SEO changes | `python scripts/verify.py` (`< 15s`) including headless browser checks |
| CI Pull Request / Push to `main` | `python scripts/verify.py --ci` via `.github/workflows/verify.yml` |
| Any security or form-endpoint diff | Confirm secret scan, `.gitignore`, and `.agents/hooks.json` guard integrity |

## Execution Steps

1. Run single-command verification: `python scripts/verify.py` (or `python scripts/verify.py --ci` on GitHub Actions).
2. Confirm duration is `< 15.0s` and check structured JSON summary via `python scripts/verify.py --json`.
3. Confirm headless browser checks pass on both `1440x900` (desktop) and `390x844` (mobile):
   - Zero JS exceptions and zero console errors.
   - Zero failed local HTTP asset requests (`status >= 400`).
   - `<h1>` contains `"Juan Cruz Escobar"`, SSR hero value proposition is non-empty, zero static counters show `"0"`, and every `<img>` has valid `alt` and loaded `naturalWidth > 0`.
4. Confirm security hygiene: zero `.env` or secret leaks, `.agents/hooks.json` runs `python ./scripts/pre_tool_guard.py`, and `.agents/plugins/integrations-template/plugin.json` remains `"disabled": true`.
5. Confirm GitHub Pages rollback readiness: `git revert <sha>` on `main`.

## Output Contract

Return a verifiable checklist report with:
- `verify.py` status (`PASS` | `FAIL`) and duration (`s`).
- `E2E_BROWSER`: `PASS` | `FAIL` (desktop + mobile counts).
- `SECURITY_AUDIT`: `PASS` | `FAIL`.
- Rollback command (`git revert <sha>`).

## References

- `scripts/verify.py` — Unified Python stdlib verification gate (`< 15s`).
- `.agents/agents/verifier.md` — Read-only verification contract.
- `.agents/agents/security-audit.md` — Security audit checklist.

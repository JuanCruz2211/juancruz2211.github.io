# Portfolio (`juancruz2211.github.io`) — Agent & Engineering Charter

## Communication & Artifact Language
- **Repository Technical Artifacts:** All verification scripts, identifiers, CSS/JS comments, commit messages, CI workflows, ADRs, skills, and custom agent definitions MUST be written in **technical English**.
- **User-Facing Communication & Portfolio Copy:** All conversational replies, implementation plans, status summaries, and verification reports addressed to the user MUST be written in **Spanish**. Visible portfolio UI copy uses **professional Rioplatense Spanish**.

## Core Philosophy: Discovery Loop
1. **Verify Empirically Before Claiming:** Never claim layout, SEO, accessibility, or asset fixes without passing `python scripts/verify.py` (`< 15s` budget).
2. **Minimum Necessary Complexity:** Keep the live site zero-dependency static HTML5/CSS3/Vanilla JS for GitHub Pages, and keep `scripts/verify.py` 100% Python 3.13+ stdlib.
3. **Single-Command Verification:** Run `python scripts/verify.py` locally (and `python scripts/verify.py --ci` in GitHub Actions) before marking any task complete.
4. **Feedback Into Skills (ADR-0001):** Every structural bug, broken asset, SEO/SSR regression, or security flaw found during development or verification MUST update the matching file in `.agents/skills/*/SKILL.md` within the same change.

## Parallel Execution (`/swarm` & Git Worktrees)
- Assign each `/swarm` worker an isolated worktree (`workspace: "share"` or `"branch"`) and disjoint file ownership:
  - Markup, SEO & metadata: `index.html`, `favicon.svg`, `robots.txt`, `sitemap.xml`
  - Visual design & responsive layout: `styles.css`
  - Progressive enhancement & form fallback: `script.js`
  - Optimized static media: `assets/images/`
  - Verification & CI gates: `scripts/verify.py`, `.github/workflows/verify.yml`
- Avoid editing files outside your assigned slice to prevent merge conflicts.
- Keep worker tasks bounded to `<= 25-30` execution steps to prevent context degradation.

## Custom Agents & Direct Injection Proxy
Specialized agent definitions live in `.agents/agents/`:
- `architect.md` — System design, task decomposition, trade-offs, and ADRs (`model: pro`).
- `verifier.md` — **Strictly read-only** over production code. Runs `python scripts/verify.py` and headless browser E2E checks; outputs binary `PASS` or `FAIL` with numeric evidence.
- `security-audit.md` — Audits secrets, external form/link safety, least-privilege permissions, and `.agents/hooks.json` / MCP allowlists.

When spawning subagents dynamically (`invoke_subagent` / `define_subagent` / `/swarm`), read the target `.agents/agents/<role>.md` first and pass its full role contract and tool restrictions into the worker prompt.

## Progressive Skills Index
Load the matching skill from `.agents/skills/<name>/SKILL.md` only when triggered:

| Trigger Condition | Skill Path |
|---|---|
| Asset size, rendering latency, LCP/CLS, headless check speed | `.agents/skills/perf-optimization/SKILL.md` |
| Structural refactors, static contracts, error handling, ADRs | `.agents/skills/architecture-adr/SKILL.md` |
| Pre-merge checklist, release readiness, browser E2E, rollback | `.agents/skills/release-gate/SKILL.md` |

## Safety & Hook Convention
- Antigravity executes hooks declared in `.agents/hooks.json` with `cwd = .agents/`. Keep `"command": "python ./scripts/pre_tool_guard.py"` unchanged so relative path resolution works.
- Destructive commands, external deploys, credential/env access, and edits to `.agents/hooks.json` or verifier files require explicit user confirmation (enforced by `.agents/hooks.json`).
- Never hardcode secrets or bypass `PreToolUse` guards.

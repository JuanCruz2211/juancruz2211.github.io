---
name: perf-optimization
description: "Trigger: hot path, latency, memory, N+1, concurrency, caching, serialization, benchmark. Optimize code empirically with baseline checks."
license: Apache-2.0
metadata:
  author: "super-proyecto"
  version: "1.0"
---

## Activation Contract

Load this skill before modifying `core/`, `adapters/`, serialization layers, concurrency loops, caching, I/O paths, or `benchmarks/`.

## Hard Rules

- NEVER optimize speculatively without running `benchmarks/run_baseline.py` before and after the change.
- Reject any change whose `p50_ms` or `peak_rss_kib` regresses by more than `5%` against `benchmarks/baseline.json`, or whose `p95_ms` exceeds the tail threshold (`15%` and `+15 ms` floor) across confirmation.
- Only run `python benchmarks/run_baseline.py --update-baseline` when an intentional baseline shift is approved.
- Keep abstractions lean: avoid introducing caching or concurrency primitives without measured contention or N+1 evidence.

## Decision Gates

| Symptom / Area | Python 3.13+ Action | TypeScript / Node 22+ Action |
|---|---|---|
| High object allocation | Use `@dataclass(slots=True, frozen=True)` | Keep object shapes monomorphic |
| N+1 query or I/O loop | Batch keys; deduplicate before I/O | Bound `Promise.all` batches via pool |
| Heavy JSON / payload I/O | Stream NDJSON lines via generators | Stream `Buffer`/chunks; parse once |
| Blocking async path | Offload blocking work; bound via `Semaphore` | Avoid sync `fs` and regex backtracking |

## Execution Steps

1. Run baseline comparison before edits:
   `python benchmarks/run_baseline.py --compare benchmarks/baseline.json --max-regression-pct 5.0 --max-p95-regression-pct 15.0`
2. Read the stack reference ([references/python-perf.md](references/python-perf.md) or [references/ts-perf.md](references/ts-perf.md)) for targeted hints.
3. Apply the smallest change isolating allocation, batching, concurrency, or serialization overhead.
4. Re-run `python benchmarks/run_baseline.py --compare benchmarks/baseline.json --max-regression-pct 5.0 --max-p95-regression-pct 15.0` and `python scripts/verify.py`.
5. If a new bottleneck class was discovered, append the lesson to `references/` or `SKILL.md` (ADR-0001 Discovery Loop rule).

## Output Contract

Return:
- Before/after `p50_ms`, `p95_ms`, and `peak_rss_kib` deltas against `benchmarks/baseline.json`.
- Target bottleneck root cause and affected files.
- Confirmation of `scripts/verify.py` binary `PASS`.

## References

- [references/python-perf.md](references/python-perf.md) — Python 3.13+ memory, asyncio, batching, and serialization rules.
- [references/ts-perf.md](references/ts-perf.md) — TypeScript / Node 22+ V8, concurrency, and streaming rules.

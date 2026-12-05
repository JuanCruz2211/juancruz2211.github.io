# TypeScript / Node 22+ Performance Hints

## V8 Object Shapes & Allocations
- Initialize all properties on domain objects in consistent order (`createEnvelope(...)`) so V8 maintains monomorphic inline caches.
- Never delete properties dynamically with `delete obj.prop`; create clean DTOs or mark optional values `undefined` upfront.
- Use `Map` and `Set` for dynamic O(1) key lookups instead of plain objects with arbitrary user keys.

## N+1 & Bounded Concurrency
- Avoid sequential `await` inside `for...of` loops when operations are independent; batch requests or run fixed-size concurrency chunks.
- Never fire unbounded `Promise.all(items.map(...))` over thousands of items; cap concurrency to protect file descriptors and heap.

## Serialization & I/O
- Avoid synchronous `fs.*Sync` calls on active request paths; stream large payloads with `node:stream` transforms instead of buffering strings.
- Parse external JSON once at the adapter boundary and pass typed structures into `core/`.
- Keep regular expressions linear-time; reject nested quantifiers on untrusted input to prevent catastrophic backtracking.

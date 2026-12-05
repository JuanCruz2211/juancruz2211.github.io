# Python 3.13+ Performance Hints

## Memory & Allocations
- Prefer `@dataclass(slots=True, frozen=True)` for high-volume domain records to eliminate per-instance `__dict__` overhead.
- Stream large batches with generators (`Iterator[T]`) rather than building intermediate `list` copies at every pipeline stage.
- Profile heap allocations explicitly with `tracemalloc` before rewriting data structures.
- When querying Win32 memory APIs via `ctypes` on 64-bit Windows, use `ctypes.WinDLL(..., use_last_error=True)` and set explicit `argtypes` and `restype` (`wintypes.HANDLE`); bare `ctypes.windll` defaults `restype` to 32-bit `c_int` and triggers `STATUS_INVALID_HANDLE`.
- Deduplicate into a single insertion-ordered `dict[K, V]` rather than a parallel `set[K]` + `list[V]` to avoid `set` 4x table resizing, cut duplicate hash lookups, and reduce `tracemalloc` peak heap.
- Never rank hot spots using `cProfile` alone: Python call-frame overhead inflates small validation helpers while masking per-item heap/encoder allocations exposed by wall-clock + `tracemalloc` stage profiling.

## N+1 & Batching
- Deduplicate and group lookup keys in a `dict`/`set` prior to adapter calls; never query an adapter inside a per-item loop.
- Use `dict.setdefault` or local variable bindings inside tight loops to cut attribute and global lookups.

## Concurrency & I/O
- Never invoke blocking file, DNS, or HTTP I/O directly inside `async def` coroutines; isolate blocking adapters or use `asyncio.to_thread`.
- Always bound fan-out concurrency with `asyncio.Semaphore` or `asyncio.TaskGroup` limits to prevent memory spikes under backpressure.

## Serialization & Caching
- Prefer single-pass validation + serialization at adapter edges; pass typed internal records inside `core/`.
- Use `functools.lru_cache(maxsize=...)` strictly for bounded pure lookups; never cache unbounded user-keyed inputs.
- Avoid `json.dumps` inside tight loops when streaming NDJSON lines or pre-serializing static envelopes.
- Passing non-default options such as `separators=(",", ":")` to `json.dumps()` inside a loop bypasses stdlib's cached `_default_encoder` and instantiates a fresh `JSONEncoder` plus temporary `dict` per item; for fixed schemas, format exact `str` fields with `json.encoder.encode_basestring_ascii` and exact `type(v) is int` checks, falling back to a pre-instantiated module-level `JSONEncoder(...).encode` for `bool` or `str`/`int` subclasses.
- Inline field validation in tight boundary parsers using `type(v) is str` / `type(v) is int` fast paths (with `isinstance` fallback and exact `DomainError` order) and local `raw.get` bindings instead of dispatching per-field helper functions.

## Benchmark Tail Noise & Regression Gating
- Keep `latency_p50_ms` and `peak_rss_kib` gated strictly at `<= 5.0%` regression, while gating `latency_p95_ms` with a separate tail threshold (`--max-p95-regression-pct 15.0` and `--min-p95-margin-ms 15.0`) over `25-30` measured iterations (`30` default); on Windows, 15-iteration baselines compress `p95` close to `p50` so normal ~10-15 ms scheduler or GC ticks trigger false positives.
- When `latency_p50_ms` and `peak_rss_kib` pass on the first run and only `latency_p95_ms` exceeds its threshold, automatically re-run once in a fresh child process to distinguish one-off tail jitter from a reproducible regression; never re-run the benchmark in the same Python process because Win32 `GetProcessMemoryInfo().PeakWorkingSetSize` retains high-water arena growth across runs (~14% RSS inflation).

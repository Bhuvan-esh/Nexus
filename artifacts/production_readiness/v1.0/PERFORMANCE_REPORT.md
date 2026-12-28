# Performance report (CPU-only, Lenovo ThinkPad T14 Gen 3)

Hardware: 12th Gen Intel i7-1270P, 16 logical CPUs, CPU inference only. PRISM step 9000,
`PRISM_THREADS=4`. Data: dev sentences (English word inside real Kannada context). Raw
results are in `measurements/`.

## Single-request latency and memory (process benchmark)

Tool: `eval/benchmark_performance.py --limit 200 --warmup` (199 warm sentences, 375 Latin words).

| Run | PRISM load | Warm-up | First request | Mean | P50 | P95 | Per Latin word | CPU | Peak RSS |
|---|---|---|---|---|---|---|---|---|---|
| v1.0 run 1 | 0.92 s | 2.39 s | 38.7 ms | 148.2 ms | 97.5 ms | 376.5 ms | 78.6 ms | 4.0 cores | 693 MB |
| v1.0 run 2 | 1.27 s | 3.30 s | 48.9 ms | 148.7 ms | 96.1 ms | 372.2 ms | 78.9 ms | 4.0 cores | 693 MB |
| **v0 code, same session**, run 1 | | | 45.3 ms | 123.4 ms | 72.0 ms | 374.5 ms | 65.5 ms | | 689 MB |
| **v0 code, same session**, run 2 | | | 58.8 ms | 151.0 ms | 98.3 ms | 389.2 ms | 80.1 ms | | 689 MB |
| v0 as reported earlier (different session) | 1.51 s | 4.27 s | 56.1 ms | 213.0 ms | 144.1 ms | 534.9 ms | 113.0 ms | 4.0 cores | 683 MB |

**Interpretation.**
- Measured in the same session, v1.0 and v0 code are equal within run-to-run noise. The v0 runs themselves vary from 65.5 to 80.1 ms per word.
- The lower numbers compared with the earlier v0 report come from machine state, not code, so no speed-up is claimed.
- There is no latency regression. Peak RSS is +4 MB.

## Concurrent load (live server, `eval/load_test.py`)

The same 48 dev sentences were used at every level, made unique per level so there are no cache hits.
Default gate (concurrency 4, queue 32), one worker:

| Clients | 200 | Throughput | P50 | P95 | Server CPU | Server RSS max |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 48 | 6.17 req/s | 144 ms | 247 ms | 3.98 cores | 779 MB |
| 2 | 48 | 6.19 | 308 ms | 551 ms | 4.65 | 852 MB |
| 4 | 48 | 6.35 | 532 ms | 1,426 ms | 4.76 | 952 MB |
| 8 | 48 | 6.19 | 1,108 ms | 2,356 ms | 4.62 | 941 MB |
| 16 | 48 | 6.02 | 1,598 ms | 5,318 ms | 4.71 | 969 MB |

- **Throughput is flat at ~6.2 requests/s.** Inference is CPU-bound and PRISM calls are serialized (one shared model, 4 torch threads). Latency grows with queue depth, as expected. There were no errors.
- **One slow request does not block others.** While a 40-word request ran for 7.3 s, 6 short requests averaged 182 ms (max 309 ms; 22 ms when run alone), and all 6 finished before the long one. PRISM's lock is taken per word, so requests interleave.
- **Overload is bounded** (test config: gate 2, queue 4, 32 clients, 64 requests): 58 got an immediate 503 `busy` with Retry-After, 6 were served, 0 timed out, and the metrics endpoint counted 58 rejections.
- **Two uvicorn workers** (two model copies): 6.73 / 6.11 / 5.50 req/s at 1 / 4 / 8 clients, so no gain. RSS was 1,279 MB idle and **1,851 MB** under load, against ~970 MB for one worker. **Decision: one worker.**
- **Thread sweep** (v0 report, unchanged code path): 2–4 torch threads are best; 6 or more are slower.

## Memory stability

Server soak: dev sentences made unique per round, 395 requests per round.

| | Start | Round 1 | Round 2 | Round 3 | Round 4 |
|---|---:|---:|---:|---:|---:|
| Before the cache byte budget | 620 MB | 772 | 797 | 832 | – |
| **v1.0 final (64 MB LRU budget)** | 620 MB | 736 | 738 | 741 | 743 |

A cached response costs about 34 KB as a Python dict, so the old 10,000-entry limit allowed
about 330 MB. Entries are now compact JSON under a byte budget: after 1,580 entries the LRU
holds 35.7 MB of its 64 MB. RSS is flat after warm-up (+2–3 MB per 395 requests). There were
0 errors in 1,580 requests.

## Observability during load

`/api/v1/metrics` after the soak reported:
- REST latency: P50 81 ms, P95 296 ms;
- PRISM inference: mean 51 ms, P95 170 ms, 2,310 calls, 838 result-cache hits;
- model load 0.93 s;
- CPU 3.9 cores, RSS 832 MB (measured before the byte budget).

## Optimizations decided by measurement

| Option | Measured effect | Decision |
|---|---|---|
| Bounded gate + queue | Bounded latency and fast 503 under overload | adopted |
| Cache byte budget | RSS growth −90% under sustained diverse traffic | adopted |
| Second worker | +0.9 GB RSS, no throughput gain | rejected |
| int8 dynamic quantization (v0) | 1.26× faster, changes 2/395 PRISM top-1 choices | rejected |
| More torch threads (6–12) | Slower | rejected |

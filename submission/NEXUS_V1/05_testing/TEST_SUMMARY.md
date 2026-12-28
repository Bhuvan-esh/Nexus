# NEXUS V1: Test Summary

Run on 2026-12-26 at the end of final submission preparation (after all documentation and Dockerfile changes).

| Suite | Command | Result |
|---|---|---|
| Full automated suite (PRISM replaced by a deterministic fake) | `TESTING=1 REDIS_PORT=1 python -m pytest -q tests/ --ignore=tests/smoke_test_live.py` | **273 passed, 111 subtests passed, 0 failed** (15.3 s); 1 deprecation warning (Starlette/httpx) |
| Real PRISM checkpoint (step 9000) | `PRISM_ENABLED=1 TESTING=1 REDIS_PORT=1 python -m pytest -q tests/test_mixed_language.py tests/test_text_preservation.py tests/test_candidate_generation.py tests/test_prism_integration.py` | **48 passed, 19 subtests passed, 0 failed** |
| Live smoke test | `python tests/smoke_test_live.py` (needs a running server) | not run in this pass |

The suite has 39 test files. Coverage areas: phonetics, akshara and sandhi rules, the STAIR retriever, fusion and confidence, the three-engine
coordinator, text preservation (19 edge-case categories), mixed-language routing, the API error contract, WebSocket streaming, caching,
auth and persistence, adaptive-learning validation, production regression, and real-model PRISM integration.

Raw output: `final_suite.txt`, `final_suite_junit.xml`, `real_prism_suite.txt`.

# WebSocket test report

Endpoints:
- `/api/v1/transliterate/ws` (also `/api/...`) returns the same response object as REST, one per message;
- `/ws/transliterate` (frontend `stream.js`) streams `stage` / `token` / `span` / `done` events.

Both use the shared service: validation, size limits, bounded concurrency, timeouts and
sanitized errors. The legacy endpoint also uses the response cache.

| Test | Result |
|---|---|
| Invalid JSON → `invalid_json` error; **the connection stays open** and the next message is answered | ✅ `test_legacy_ws_errors_keep_connection_open` |
| JSON array instead of object → `invalid_input` (previously an `AttributeError` closed the socket) | ✅ |
| Non-string `text` → `invalid_input` | ✅ |
| Text longer than 5,000 characters → `input_too_large`; message over 64 KB → `input_too_large` | ✅ `test_oversized_ws_message_bytes` |
| Unpaired surrogate → `invalid_unicode` | ✅ |
| Frontend endpoint: errors are `{"type":"error","message","code","request_id"}` events, which `stream.js` turns into `onError`; the connection survives | ✅ `test_frontend_ws_errors_are_events_and_connection_survives` |
| Frontend contract: `done.final`, `total_ms`, token `pre` separators, candidate scores in [0,1] | ✅ `test_stream_contract`, `test_end_to_end::test_websocket_stream_contract` |
| **Consistency:** REST, legacy WebSocket and frontend WebSocket give identical output for mixed, English, Kannada-only and multi-space/newline input | ✅ `test_rest_legacy_ws_and_frontend_ws_agree` |
| All 13 production-regression categories: WebSocket `final` equals REST `primary_output` | ✅ `test_production_regression::test_all_categories` |
| Mixed sentence routes English words over the WebSocket too | ✅ `test_mixed_sentence_routes_via_websocket_too` |
| No exception text in error events (the old code sent `f"... {exc}"`) | ✅ code review + tests |

Event payloads and errors never include filesystem paths: the PRISM stage reports
`public_status()`.

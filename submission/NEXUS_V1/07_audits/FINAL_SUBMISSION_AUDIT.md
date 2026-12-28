# NEXUS V1: Final Submission Audit

Date: 2026-12-26. Repository: `~/Desktop/Nexus-main` (branch `main`, HEAD `cd5959f`, **no commit, push, amend, reset or stash made**).
Working log and raw evidence: `artifacts/final_submission/20261226T100601/`.

## 1. Recommendation

**NEXUS V1 is ready for submission.** All six tasks are complete. The held-out test gave **76.92% top-1** (455 examples, evaluated once).
273/273 tests pass. No credentials were found. Docker is verified.
Before submitting, decide on the manual items in section 9. The only one that matters for marks is presenting PRISM's held-out result honestly,
and the report, README and demo guide already do that.

## 2. Task summary

| # | Task | Status | Output |
|---|---|---|---|
| 1 | Final held-out test evaluation | ✅ Complete (run once) | `FINAL_HELDOUT_EVALUATION_REPORT.md`, `artifacts/final_heldout/20261226T100717/` |
| 2 | Git and security audit | ✅ Complete (no commit; recommendations need approval) | `FINAL_GIT_SECURITY_AUDIT.md`, `.gitignore` additions |
| 3 | README cleanup | ✅ Complete | `README.md` (backup: `artifacts/final_submission/…/baseline/README_before_cleanup.md`) |
| 4 | Docker verification | ✅ Verified (1 Dockerfile fix; 1 host-permission requirement documented) | `DOCKER_VERIFICATION_REPORT.md` |
| 5 | Live demo preparation | ✅ Complete | `DEMO_GUIDE.md`, `demo/demo_dataset.csv`, `demo/demo_dataset.jsonl`, `demo/demo_raw_run.json` |
| 6 | Final report and submission package | ✅ Complete | `NEXUS_Project_Report_Final.pdf` (original preserved), `submission/NEXUS_V1/` |

Blocked tasks: none. Incomplete: none. Skipped by design: see section 8.

## 3. Held-out evaluation

| | Development (395, tuning) | **Held-out test (455, once)** |
|---|---:|---:|
| Top-1 | 76.46% | **76.92%** (95% CI 72.97–80.88%) |
| Top-3 / Top-5 | 82.03% / 82.03% | **83.30% / 83.96%** |
| MRR | 0.7903 | **0.8013** |
| In-lexicon / out-of-lexicon top-1 | 89.58% / 41.12% | **88.73% / 39.45%** |
| PRISM top-1 effect | +2.03 pts | **+0.00 pts** (CER 8.17% → 7.56%) |

- The pre-flight checks all passed: 455 rows, 455 unique ids, test file hash unchanged, no previous test run, weights tuned on dev only, STAIR built from train only,
  0 duplicate rows, 1 sentence overlapping with train (0.2%, reported).
- The run used the unchanged production pipeline through `POST /api/v1/transliterate` with real PRISM (step 9000). 455/455 returned HTTP 200, and the sentence invariants held on 455/455.
- **Important finding:** PRISM's +2.03-point dev top-1 gain did not carry over. All documents now say so.
- The test results were not used for any tuning or configuration decision. The `COMPLETED` marker blocks reruns.

## 4. Test results (final run, after all changes)

| Suite | Result |
|---|---|
| `pytest tests/` (fake PRISM) | **273 passed, 111 subtests, 0 failed** |
| Real-PRISM suites (4 files) | **48 passed, 19 subtests, 0 failed** |

## 5. Integrity verification (after all changes)

| Check | Result |
|---|---|
| PRISM checkpoint `best.pt` | ✅ `d53df1b0…` unchanged |
| Tokenizer `prism_kn16k.model` | ✅ `2a01311a…` unchanged |
| Fusion weights `app/core/fusion_weights.json` | ✅ `2973ad44…` unchanged; no diff against HEAD |
| Datasets (`eval/data/*.jsonl` ×7, `eval/dataset.json`) | ✅ all hashes unchanged; no diff against HEAD |
| STAIR inputs (`data/stair/*` ×3) | ✅ unchanged |
| Development results (`production_readiness/v1.0/metrics.json`, `production_improvement/…/final_dev_eval/metrics.json`) | ✅ unchanged |
| Application source (`git diff HEAD -- app src`) | ✅ identical before and after (sha256 `5b8fb873…`). No model, scoring, candidate or STAIR code changed. |
| Local databases (`nexus.db`, `data/nexus_users.db`) | ✅ not modified (mtimes 25 Dec / 23 Dec), not copied |
| Submission package | ✅ no `*.db`, `.env*`, `*.pkl`, `*.pt`, private keys or tokens. No personal e-mail addresses. Home paths shortened to `~`. |

Evidence: `artifacts/final_submission/20261226T100601/baseline/hashes_before.sha256`, `hashes_after_verify.txt`.

## 6. Files created

| File | Purpose |
|---|---|
| `FINAL_HELDOUT_EVALUATION_REPORT.md` | Task 1 report |
| `eval/final_heldout_eval.py` | One-shot held-out wrapper (checks hashes, lifts the test guard once, writes the COMPLETED marker) |
| `artifacts/final_heldout/20261226T100717/{metrics.json, per_example.jsonl, evaluations.pkl, frozen_inputs.sha256}`, `artifacts/final_heldout/COMPLETED` | Held-out results |
| `FINAL_GIT_SECURITY_AUDIT.md` | Task 2 report |
| `DOCKER_VERIFICATION_REPORT.md` | Task 4 report |
| `DEMO_GUIDE.md`, `demo/demo_dataset.{csv,jsonl}`, `demo/demo_raw_run.json` | Task 5 |
| `NEXUS_Project_Report_Final.pdf` | Corrected final report (22 pages) |
| `submission/NEXUS_V1/` (33 files, incl. `SHA256SUMS`) | Submission package (`INDEX.md` explains its layout) |
| `FINAL_SUBMISSION_AUDIT.md` | This file |
| `artifacts/final_submission/20261226T100601/` | Baseline hashes, Git status before, README backup, Docker build/run logs, `Dockerfile.before_fix`, `verify.override.yml`, test logs |

## 7. Files modified

| File | Change |
|---|---|
| `README.md` | Rewritten from verified facts (backup kept). Removed: the Streamlit prototype, “63 test suites”, October-2026 dates, the broken tree, duplicate headings, the wrong clone URL. Added: dev vs held-out results, PRISM specifications and training, API table, licence section, limitations. |
| `.gitignore` | Appended: `**/.env.local`, key/cert patterns, `artifacts/**/*.pkl`, `*.sqlite*` |
| `Dockerfile` | One line added in the runtime stage: `RUN chmod -R a+rX /opt/nltk_data` (fixes the container hang; see the Docker report) |

`NEXUS_Project_Report.pdf` (the original) was **not modified**.

### Report corrections (original → final)
- Section 1: the “readiness assessment / to-do list” was replaced by the verified final status and dev vs held-out results.
- Abstract and conclusion: results now come from the held-out test. PRISM is described accurately (a dev gain that did not carry over to test).
- Results: methodology section, dev and test tables, error analysis, and the Mendel PRISM-context example and the hospital translation example added.
- Limitations: PRISM result, translation leaks and exonym inconsistency added. The outdated “test set not run” and “Docker not built” items were removed.
- Adaptive-learning gates corrected to match `validation_worker.py`: (A) phonetic/orthographic sanity, (B) multi-user consensus, (C) STAIR ToC slot.
- The unverified “134k words” CMUdict size was removed. The Sangraha licence was corrected to CC BY 4.0. Security changed to “HS256 JWT, bcrypt (PBKDF2 fallback)”. The WebSocket paths were corrected.
- A **References** section was added (11 real, verifiable works: BERT, Transformer, SentencePiece, Unigram LM, MLM scoring, IndicLLMSuite, CMUdict, g2p-en, Wikipedia dump, Unicode, AdamW).

## 8. Skipped or not done (with reasons)

| Item | Reason |
|---|---|
| Commit / push | Not approved. The suggested commands are in `FINAL_GIT_SECURITY_AUDIT.md` §5. |
| `git rm --cached` of the obsolete `PRISM/artifacts/checkpoints/*.pt` (82 MB) | Changes what is tracked, so it needs approval |
| Replacing the team member's Gmail in frontend demo data | User-facing source change; your decision |
| Changing the weak `POSTGRES_PASSWORD` defaults in `docker-compose.yml` | Deployment decision; reported |
| `chmod a+r` on `best.pt` | No changes to PRISM artifacts, including permissions. A verification-only override was used instead. |
| Starting the full `docker-compose.yml` stack (Postgres, Kafka) | Optional stack; port conflicts possible; config validated only |
| Evaluating `translit_test_reviewed.jsonl` (100) | Not requested; it would be a second look at test data |
| Fixing demo failures (Einstein, hydrogen, hospital) | Production algorithms must not change. They are documented and avoided in the demo. |
| Live smoke test (`tests/smoke_test_live.py`) | Docker endpoint checks covered a live server instead |

## 9. Remaining manual actions

1. **Review and commit** (on a branch), using the file list in `FINAL_GIT_SECURITY_AUDIT.md` §5. Then push only if you want to.
2. Optional cleanups that need your approval: untrack the obsolete PRISM checkpoints; replace the demo Gmail address; use env vars for the Postgres passwords; remove the stray `~/.git`.
3. To deploy with Docker: `chmod a+r ~/Desktop/PRISM/artifacts/prism-s-v1/best.pt`. To free 2 GB: `docker rmi nexus-api:1.0.0`.
4. Rehearse the demo with `DEMO_GUIDE.md`. Start the backend before the frontend and send one warm-up request.
5. Optional: ask a Kannada speaker to review `data/evaluation/reviewed_v1/review_sheet.csv` (24 labels).
6. Distribute the PRISM checkpoint and tokenizer separately from Git (with their SHA-256 hashes) if the examiners need to run the system.

## Appendix: SHA-256 of original files whose copies in this package had home paths shortened
    265a927b0fe0380d4c727e196d788e3da2c82d3cce75ae18486a7927243fb9cc  04_evaluation/heldout_test/metrics.json
    f2fcee8ed657c69fdef1ac05d2a0a48119b21ac70e23626d871fd174dcfe52a2  04_evaluation/development/metrics.json
    2973ad4418233675110c677f140dc751448835e1a08c42280f0817685fae23e7  04_evaluation/development/fusion_weights_used.json

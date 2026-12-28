# NEXUS V1: Final Git and Security Audit

Date: 2026-12-26. Repository: `~/Desktop/Nexus-main`, branch `main`, HEAD `cd5959f`.
**Nothing was committed, pushed, amended, reset, deleted or removed from history.** The only change this audit made is to `.gitignore`
(new patterns appended at the end, nothing removed). No secret values were printed. Every value check below reports only
the variable name, a classification and a length.

## 1. Verdict

| Area | Status |
|---|---|
| Real credentials, tokens or private keys in tracked or untracked files | ✅ **None found** |
| Local databases (`nexus.db`, `data/nexus_users.db`, other `*.db`) | ✅ Ignored, not tracked, not in Git history |
| `frontend/.env.local` | ✅ Ignored and not tracked. It contains only `VITE_API_URL`, a localhost URL, so it is not a secret. |
| `.env` / `.env.local` at the root | ✅ Not present |
| `.env.example` (tracked) | ✅ Placeholders only. `DATABASE_URL` uses a `[PLACEHOLDER]` password and `[HOST]:[PORT]`. The SMTP values are empty or placeholders. |
| Weak default passwords in `docker-compose.yml` | ⚠️ `POSTGRES_PASSWORD` is set to a weak literal default on lines 18, 58 and 90 (local development stack only). Recommended: `${POSTGRES_PASSWORD:?}`. Not changed, because it is a deployment-config decision for you. |
| Default `SECRET_KEY` | ⚠️ `app/core/config.py:33` falls back to a development key when `SECRET_KEY` is unset. `deploy/docker-compose.cpu.yml` requires `${SECRET_KEY:?}`, so that is safe. Set `SECRET_KEY` for any non-local run. |
| Personal e-mail addresses in source | ⚠️ A team member's Gmail address appears as demo data in `frontend/src/pages/Auth.jsx:44` and `frontend/src/components/Sidebar.jsx:128`, and in a comment in `src/auth.py:294`. It is already in the Git history (HEAD). Consider replacing it with `demo@example.com`. Not changed, because it is a user-facing source change. |
| Absolute personal paths | ℹ️ `/home/s-md-naqeeb/...` appears in `app/core/fusion_weights.json` (provenance, frozen; must not be edited), `eval/fusion_cv.py:223` and 19 generated artifact files. Low risk (it reveals only the Linux username). |
| Model checkpoint policy | ⚠️ Inconsistent. See section 4. |

## 2. Secret scan method

Every tracked file plus every untracked, non-ignored file (`git ls-files -co --exclude-standard`) was scanned, skipping binaries,
for: private-key headers, AWS, GitHub, OpenAI-style, Hugging Face, Google and Slack tokens, JWTs, `password|secret_key|api_key|token = "…"`
assignments, `postgres://user:pass@` URLs and Gmail addresses. The hits were then checked by hand with the values masked:

| Hit | Assessment |
|---|---|
| `.env.example:2` postgres URL | Placeholder password, not a credential |
| `eval/ui_check.mjs:44` password literal | A throw-away password used by the UI test to create a temporary account. Not a real credential. |
| `tests/test_*.py` `token=` | Linguistic tokens (`"bengaluru"`), not secrets |
| `tests/test_auth.py` Gmail | Test fixture address |
| Frontend demo Gmail | See the verdict table (personal data, not a credential) |

## 3. Git status (before this audit's changes)

- **Modified (22):** `Dockerfile`, `docker-compose.yml`, `requirements.txt`, 16 files under `app/`, and 3 tests. This is the v1.0 production-readiness work (`artifacts/production_readiness/v1.0/CHANGELOG.md`).
- **Untracked (non-ignored), 174 files, ~10 MB:** `.dockerignore`, `app/core/metrics.py`, `app/services/`, `spelling_reading.py`, `deploy/`,
  `scripts/`, `eval/*.py` (7 tools), 6 new test files, `requirements-{dev,optional,lock}.txt`, `data/evaluation/reviewed_v1/` and `artifacts/`.
- **Ignored (correctly):** `.venv/`, `PRISM/.venv/`, `__pycache__/`, `*.db` (4 local databases), `frontend/.env.local`, `frontend/dist/`,
  `frontend/node_modules/`, `eval/.cache/`, `eval/data/translit_train.jsonl`, `eval/data/prism_ranking_train.jsonl`, `data/corpus/train-00000.parquet`,
  `PRISM/data 1/`, `PRISM/datasets/`, `PRISM/backups/`.

### `.gitignore` additions (appended)
```
**/.env.local
*.pem  *.key  *.p12  *.pfx  id_rsa*  id_ed25519*
artifacts/**/*.pkl          # pickled engine evaluations: large, regenerable, unsafe to unpickle from untrusted sources
*.sqlite  *.sqlite3
```
This keeps the 9.6 MB `train_evaluations.pkl` and the held-out `evaluations.pkl` local. Their metrics and per-example JSON stay committable.

## 4. Model checkpoint and tokenizer distribution

| Item | Location | In Git? |
|---|---|---|
| **Production PRISM checkpoint** (step 9000, `d53df1b0…`, 30 MB) | `~/Desktop/PRISM/artifacts/prism-s-v1/best.pt`, outside this repository | No |
| **Production tokenizer** (`prism_kn16k.model`, `2a01311a…`) | `~/Desktop/PRISM/artifacts/tokenizer_v2/`, outside this repository | No |
| Old PRISM snapshot | `Nexus-main/PRISM/`: 46 tracked files, including `artifacts/checkpoints/checkpoint-5.pt` and `checkpoint-10.pt` (41 MB each, early smoke-test checkpoints) and an old tokenizer `artifacts/tokenizer/prism.model` | **Yes** |

The intended policy (`artifacts/production_readiness/v1.0/DOCKER.md`, `README.md`) is that PRISM lives **next to** NEXUS (`$PRISM_HOME`, default `../PRISM`)
and is mounted read-only. The production model is **not** shipped in Git or in the image. The tracked `Nexus-main/PRISM/` snapshot does not match that policy:
it is not the model NEXUS uses, and it adds 82 MB of obsolete checkpoints. `Nexus-main/PRISM/` also contains its own `.git` directory.

A related finding: `~/Desktop/PRISM` is not a Git repository of its own. Git commands there resolve to a stray repository at your **home directory**
(branch `feature/prism-model-completion`, no commits). The production model therefore has no version control. Its integrity is recorded
only by the SHA-256 hashes in the artifacts.

**Recommended (needs your approval, not done):**
1. `git rm -r --cached PRISM/artifacts/checkpoints PRISM/artifacts/tokenizer` (stops tracking the files and keeps them on disk). The files stay in the old history.
2. Distribute `best.pt` and `prism_kn16k.model` separately (for example a Release asset or Hugging Face), with their SHA-256 hashes, or zip them with the submission.
3. Remove the stray `~/.git` at some point, so that nobody runs `git add` in the home directory by accident.

## 5. Files recommended for the final commit

Commit everything currently modified plus these untracked paths (all checked; no secrets):

```
.gitignore  .dockerignore  Dockerfile  docker-compose.yml  deploy/  scripts/
requirements.txt  requirements-dev.txt  requirements-optional.txt  requirements.lock.txt
app/            (16 modified files + app/core/metrics.py, app/services/, phonetic/spelling_reading.py)
tests/          (3 modified + 6 new test files)
eval/benchmark_performance.py eval/candidate_analysis.py eval/fusion_cv.py eval/load_test.py
eval/pipeline_eval.py eval/stair_support_eval.py eval/tune_candidates.py eval/final_heldout_eval.py
data/evaluation/reviewed_v1/
artifacts/      (*.pkl now ignored)
README.md  FINAL_HELDOUT_EVALUATION_REPORT.md  FINAL_GIT_SECURITY_AUDIT.md
DOCKER_VERIFICATION_REPORT.md  DEMO_GUIDE.md  FINAL_SUBMISSION_AUDIT.md
NEXUS_Project_Report.pdf  NEXUS_Project_Report_Final.pdf  submission/
```

Suggested commands (**not run**; run them only if you approve):
```bash
cd ~/Desktop/Nexus-main
git checkout -b release/v1.0-submission
git add -A            # .gitignore now excludes databases, env files, pickles, caches
git status            # review: no *.db, .env*, *.pkl, node_modules, .venv
git commit -m "NEXUS V1.0: production readiness, held-out evaluation, submission package"
```

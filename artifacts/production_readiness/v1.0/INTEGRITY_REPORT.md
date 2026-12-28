# Integrity report

The baseline was recorded before any v1.0 modification (2026-12-25 21:27) and re-verified
after all work: implementation, test runs, dev evaluation, load tests, soak, clean install
and live servers.

| Check | Result | File |
|---|---|---|
| 51 protected files: PRISM `best.pt`, `checkpoint-9000.pt`, tokenizer `.model`/`.vocab`, `app/core/fusion_weights.json`, dev/train datasets and PRISM ranking files, STAIR lexicon and frequency file, NEXUS dictionary, PRISM manifest and train/validation text, every PRISM evaluation artifact incl. `fusion_step9000_baseline/`, `eval/.cache/*`, `eval/results/*`, `eval/results.json` | **51/51 SHA-256 identical** | `integrity/protected_before.sha256` = `protected_after.sha256`; `protected_verify.txt` |
| `best.pt` | `d53df1b079a91de6…` unchanged | |
| Original `fusion_weights.json` | byte-identical to `backups/fusion_weights.original.json` (`2973ad44…`) | |
| Previous deliverable `artifacts/production_improvement/20261225T204729/` | **60/60 files identical** | `v0_deliverable_verify.txt` |
| Test and gold datasets (7 files) | never opened (metadata recorded with `stat` only); size, mtime and inode identical | `test_gold_stat_before.txt` / `_after.txt` |
| Access guard | every pytest, evaluation and live-server run imported `protect_guard` (an audit hook that blocks opening test/gold paths); no block was triggered. Evaluation tools also refuse those paths. | |
| PRISM repository | `git status` identical; no file in `~/Desktop/PRISM` was written | `git_prism_before/after.txt` |
| NEXUS repository | HEAD `cd5959f` unchanged; **no commit, no push, no stash**; changes listed in `git_nexus_after.txt` and `source_changes.patch`; new files in `new_files.txt` | |
| Backups before modifying critical configuration | `backups/pre_v1_worktree.tar.gz` (Dockerfile, compose, requirements, app, src, eval scripts, tests), `pre_v1_uncommitted.patch`, `fusion_weights.original.json` | `backups/` |
| Runtime database `nexus.db` | untouched (tests used in-memory SQLite; servers used scratch databases) | |
| Shared Redis | never contacted (`REDIS_PORT=1` in all runs) | |
| PRISM training | none | |

## Unexpected events

* The clean-install run initially failed to download NLTK data (nltk 3.10 path security) and to load PRISM (missing `pyarrow`). Both were real defects; both were fixed and the runs repeated. Logs: `test_results/clean_install_log.txt`.
* An A/B benchmark of the v0 code first ran without PRISM (wrong `PRISM_HOME` in the extracted copy). That result was discarded and the run repeated with PRISM. Only the valid runs are reported.
* No protected or pre-existing file was affected by any of these.

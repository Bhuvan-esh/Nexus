# Integrity report

Baseline recorded before any modification (2026-12-25 20:47 IST); re-verified
after all work, including the final test run, evaluations and live-server check.

| Check | Result |
|---|---|
| Protected files (51): PRISM `best.pt`, `checkpoint-9000.pt`, tokenizer (.model/.vocab), production `app/core/fusion_weights.json`, dev/train datasets and PRISM ranking files, STAIR attested lexicon and frequency file, NEXUS dictionary, PRISM manifest and train/validation text, every existing evaluation artifact (`PRISM/artifacts/eval/prism-s-v1/**`, including `fusion_step9000_baseline/`, `eval/.cache/*.pkl`, `eval/results/*`, `eval/results.json`) | **51/51 SHA-256 identical** (`protected_before.sha256` == `protected_after.sha256`; `sha256sum -c` log in `protected_verify.txt`) |
| `best.pt` | `d53df1b079a91de6…` unchanged (step 9000) |
| Production fusion weights | `2973ad4418233675…` unchanged; experimental weights saved only to `fusion_experiments/experimental_weights_step9000.json` |
| Test and gold datasets (`translit_test*.jsonl`, `prism_ranking_test.jsonl`, `eval/dataset.json`, `kannada_benchmark.json`, PRISM `test.txt`, `tokens/test.bin`) | Recorded by metadata only (size, mtime, inode), never opened. Metadata identical before and after (`test_gold_stat_*.txt`) |
| Access guard | Every test and evaluation run used an audit hook that blocks opening any test/gold path (`protect_guard`); no block was triggered. The evaluation tools also refuse those paths. |
| PRISM repository | `git status` identical before and after; no file in PRISM was modified |
| NEXUS repository | HEAD `cd5959f` unchanged; no commit, no push, no stash. Modified tracked files: see `git_nexus_after.txt` and `source_changes.patch`; new files: `new_files.txt` and `artifacts/` |
| Runtime database `nexus.db` | Untouched (tests used in-memory SQLite; evaluation and live checks used a scratch DB) |
| Shared Redis | Not used (`REDIS_PORT=1` in all runs) |

## Unexpected event (resolved)

Early outputs were written to an accidental nested path
`Nexus-main/Nexus-main/artifacts/...`, because a relative path was used from inside
the repository. All 35 files were moved into this deliverable directory with no
conflicts, and the empty nested directory (created in this session, containing
only these outputs) was removed. No protected or pre-existing file was involved.

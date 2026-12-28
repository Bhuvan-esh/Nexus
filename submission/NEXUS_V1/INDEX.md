# NEXUS V1: Submission Package

English-to-Kannada phonetic transliteration with three engines (Phonetic, STAIR and PRISM, a 7.47 M-parameter Kannada masked language model trained from scratch).
Team: J Bhuvanesh, S. Md. Naqeeb, Nitin S. Guide: Dr. Girish L. December 2026.

**Final held-out test result (455 examples, evaluated once):** top-1 **76.92%**, top-3 83.30%, top-5 83.96%, MRR 0.801.
Development (395, used for tuning): top-1 76.46%. **Tests:** 273 passed (+48 with the real model). **Docker:** verified.

| Folder | Contents |
|---|---|
| `01_report/` | `NEXUS_Project_Report_Final.pdf`: the final project report |
| `README.md` | Project README (install, run, API, results) |
| `02_architecture/` | System architecture diagram (PNG, PDF) |
| `03_demo/` | `DEMO_GUIDE.md` (6-minute script, examples, examiner Q&A) and the annotated demo dataset (50 inputs, CSV/JSONL) |
| `04_evaluation/` | `FINAL_HELDOUT_EVALUATION_REPORT.md`; held-out and development `metrics.json`; the fusion weights used |
| `05_testing/` | `TEST_SUMMARY.md` and raw test logs |
| `06_deployment/` | `DOCKER_VERIFICATION_REPORT.md`, endpoint checks, the verification override |
| `07_audits/` | `FINAL_GIT_SECURITY_AUDIT.md`, `FINAL_SUBMISSION_AUDIT.md` |
| `08_supporting_docs/` | Installation, reproducibility, performance, API, WebSocket, cache, mixed-language and STAIR reports (v1.0), PRISM integration |

Not included on purpose: source code (it lives in the repository), databases, environment files, model checkpoints, pickled evaluations,
per-example test labels and corpus data. For readability, absolute home-directory paths in the copied files were shortened to `~`. The original files'
SHA-256 values are listed in `07_audits/FINAL_SUBMISSION_AUDIT.md`.
Links in `README.md` point to files at the repository root. The same documents are in the folders above.

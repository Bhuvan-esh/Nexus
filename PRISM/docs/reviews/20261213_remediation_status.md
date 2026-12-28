# PRISM Claude Remediation Status

## Source evidence

- Primary review: `docs/reviews/20261213_final_readiness_review.txt`
- Follow-up challenge: `docs/reviews/20261213_remediation_challenge_review.txt`
- No separate Claude report by the project owner was available in the workspace.

| Finding | Status | Evidence |
|---|---|---|
| 1. Non-finite loss before optimizer | PARTIAL | Loss and gradient checks occur before optimizer updates; fp16 bad-loss behavior is still being verified on real CUDA hardware. |
| 2. Repeated non-finite loss termination | PARTIAL | CPU/bf16 raises; fp16 loss and gradient counters stop after 100 consecutive bad losses/gradients. CUDA behavior needs hardware test. |
| 3. Shuffle across epochs/sources | PARTIAL | Epoch-varying shuffle-buffer mixing exists, but source sections larger than the buffer are not globally interleaved. |
| 4. Reject corpus special literals | FIXED | `filter_text_record` rejects `[PAD]`, `[UNK]`, `[CLS]`, `[SEP]` and `[MASK]`; `iter_text` applies it. |
| 5. Tokenizer fingerprint | FIXED | `tokenizer_fingerprint()` is stored in checkpoints and checked by scoring/resume/evaluation when present. Legacy checkpoints without it emit compatibility warning behavior rather than being rejected. |
| 6. Reproducible evaluation | FIXED | MLM evaluation accepts seed 13 and seeds torch; candidate ranking normalizes gold/candidates. |
| 7. Candidate ranking normalization/ties/top-k | FIXED | Mean candidate-span PLL is retained; ranking ties sort lexically; top-k uses the actual candidate count. |
| 8. Dataset manifest/rejection stats | FIXED | Manifest now records source SHA-256 values, seed, percentages, raw/count/rejected totals and split-overlap limitation. |
| 9. Kannada/Unicode filtering | PARTIAL | NFC/BOM/ZWSP/soft-hyphen normalization, joiners and safe HTML matching are implemented. Ratio parameter and mixed-script policy need a real corpus. |
| 10. Near-duplicate detection | PARTIAL | Exact deduplication is implemented; near-duplicate removal is explicitly not implemented in the manifest and recovery report. |
| 11. Resume reproducibility/metrics | PARTIAL | Settings and RNG/scaler metadata are saved, metrics are truncated to the resume step, and `max_steps`/warmup settings are checked. Cross-run loader-random-state exactness still needs a full resume test. |
| 12. Validation during training | PARTIAL | Optional validation loss and `--validation-every` are implemented; early stopping/best-checkpoint selection is not. |
| 13. Candidate scoring efficiency | PARTIAL | Candidate-span positions are masked as a batch in one forward pass. Sentence PLL remains single-row. |
| 14. Comprehensive tests | PARTIAL | 26 tests cover current model, tokenizer, data, ranking metric, shuffle packing and short CPU training, resume, validation and scoring smoke tests. Full resumed-continuation, real-corpus and GPU verification remain. |
| 15. Documentation | PARTIAL | Progress, readiness, data recovery and review reports are synchronized to current evidence. Real-corpus claims remain blocked. |

## Low-severity findings

- Padding attention mask is copied before per-row modifications.
- `from_checkpoint` restores CPU/CUDA device placement and tied weights.
- Atomic checkpoint writes include file `fsync` before rename.
- Directory fsync and old-checkpoint retention policy remain improvement items.
- Candidate score batching is per candidate span, not across all candidates.
- CLI encode/count-tokens can be further normalized in a later milestone.

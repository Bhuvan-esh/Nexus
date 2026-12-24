# PRISM Evaluation Report

## Automated status

- Unit suite: 26 tests pass in the final technical verification run.
- Existing checkpoint loading: verified in a fresh process for steps 5 and 10.
- Forward pass, padding, masking, overfit smoke test and checkpoint shape: verified.
- Candidate scoring CLI: verified on CPU.
- Added a streaming `prism evaluate` MLM command for loss, perplexity, top-1 and top-5 accuracy.

## Model quality status

Held-out validation/test loss, masked-token accuracy, top-k accuracy, perplexity and qualitative real-corpus predictions are **not available**.

The existing step-10 checkpoint was trained on 500 repetitive synthetic lines for 10 steps. A score of `-139.5831561088562` was returned for one synthetic Kannada/context smoke input; this number is not a quality metric and is not comparable without a held-out baseline.

## Current limitations

- No representative Kannada validation corpus
- No held-out Kannada test corpus
- No real-corpus baseline checkpoint
- No top-k or token-category evaluation
- No inference benchmark baseline beyond a single CPU smoke run

These items remain blocked until the Git LFS corpus payloads are retrieved and audited.

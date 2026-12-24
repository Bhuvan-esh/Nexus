# PRISM Training Report

## Existing smoke training

- Checkpoints: steps 5 and 10
- Preset: PRISM-S
- Vocabulary: 300 pieces
- Parameters: 3,434,028
- Device: CPU
- Seed: 13
- Batch size and accumulation values are not recorded in checkpoint metadata.
- Step-1 through step-10 losses are recorded in `artifacts/checkpoints/metrics.jsonl`.
- Final logged loss: 4.7948431968688965

The recorded run was a smoke-test or initialization run, not a complete pretraining program. It cannot establish convergence or language-model quality.

## Resume readiness

Both checkpoints contain model, optimizer and scheduler state and can be loaded in a fresh process. Resume configuration matching is implemented, but production resume should verify:

- tokenizer path and vocabulary
- model preset/configuration
- data checksum
- seed
- exact start step

## Full-training status

Full training was not attempted because the processed text is synthetic, validation/test splits are missing, and real corpus payloads are unavailable as Git LFS pointers.

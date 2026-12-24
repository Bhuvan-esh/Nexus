# PRISM Dataset Audit

## Available local data

`data/processed/train.txt` is 500 lines of generated Kannada text. The repeated template and numeric suffixes indicate a smoke-test or synthetic corpus, not a representative linguistic corpus.

No validation or test text exists in `data/processed/`.

The Aksharantar JSON files are English-to-Kannada pairs. They are not suitable as ordinary PRISM MLM pretraining text without a separately justified filtering or supervised objective.

## External corpus status

The NEXUS checkout contains Git LFS pointers instead of payloads:

- `indiccorp/kan_Knda_0000.parquet`: pointer to 215,774,754 bytes
- `train-00000.parquet`: pointer to 197,600,291 bytes

Licences and source provenance must be confirmed before either payload is used. The payload names should not be accepted as verified licences.

## Required actions before training

1. Install Git LFS and retrieve the payloads.
2. Audit text columns and report row, word and character counts.
3. Confirm source licences and attribution.
4. Filter to Kannada-script ground-truth text; do not silently use Romanized text.
5. NFC normalize and deduplicate exact documents across sources.
6. Create deterministic document-level train/validation/test splits.
7. Verify overlap and report exact counts, checksums and leakage.
8. Train the tokenizer on the training split only.

## Dataset integrity decision

No real-corpus training has been performed. The current synthetic corpus must not be used to claim Kannada language-model quality.

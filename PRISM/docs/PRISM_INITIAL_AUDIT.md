# PRISM Initial Audit

## Repository state

- Project branch: `feature/prism-model-completion`
- Git root was in the user's home directory; there were no commits and the project had no existing commit history.
- Baseline unit suite: 9 tests pass.
- A timestamped source/data/checkpoint backup was created under `backups/`.

## Existing implementation

- Encoder-only Kannada MLM Transformer.
- PRISM-S default: 256 hidden size, 4 layers, 4 attention heads, 1,024 intermediate size, 512 positions.
- PRISM-M variant: 384 hidden size, 6 layers, 6 attention heads, 1,536 intermediate size.
- SentencePiece Unigram tokenizer with byte fallback and `[PAD]`, `[UNK]`, `[CLS]`, `[SEP]`, `[MASK]`.
- Existing tokenizer vocabulary is 300 pieces.
- Existing checkpoints are at steps 5 and 10.
- Existing checkpoint loss log decreases from 5.677 to 4.603 at step 5, then rises and ends at 4.795 at step 10.
- The machine is CPU-only for this project environment (PyTorch CPU build), with 16 logical CPUs and 22 GiB RAM.

## Dataset status

- `data/processed/train.txt` contains 500 repetitive synthetic Kannada sentences.
- It contains no real train/validation/test split or held-out test corpus.
- The external IndicCorp and NEXUS parquet files are present only as 134-byte Git LFS pointer files.
- Their payload sizes are 215,774,754 bytes and 197,600,291 bytes, respectively.
- Git LFS payload retrieval has not been performed.

## Readiness decision

Full training is **blocked**, because:

1. The only processed text is synthetic and unsuitable for a production Kannada MLM.
2. Validation and test splits do not exist.
3. The real corpus payloads are unavailable locally.
4. Existing checkpoints were trained only for 10 smoke-test steps.

No full training, checkpoint overwrite, or claim of model quality will be made until real, licenced, audit-able data and separate splits are available.

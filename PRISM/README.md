# PRISM Kannada MLM

PRISM is an encoder-only Kannada Transformer trained from scratch with masked
language modelling. The default configuration follows PRISM-S in the
architecture specification: 16,000 tokenizer pieces, 4 layers, hidden size
256, 4 attention heads and 512-token sequences. PRISM-M is available with
`--preset M`, but the specification selects it only after measuring more than
100 million clean training tokens.

## Install

Use Python 3.10 or newer and install the project in a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
# For CPU-only development. For CUDA, install the matching wheel from the
# official PyTorch selector instead.
python3 -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python3 -m pip install -e .
```

Install the PyTorch wheel before the project so pip keeps the selected CPU or
CUDA build. On CPU, training works but will be slow.
Use the [official PyTorch selector](https://pytorch.org/get-started/locally/)
to choose the right wheel for the target GPU.

## Obtain and audit the NEXUS data

Set `NEXUS_REPO` to the path of a NEXUS checkout. Its parquet and database
files may contain Git LFS pointer text rather than payloads. Install Git LFS,
then fetch the corpus from that checkout:

```bash
NEXUS_REPO=/path/to/Nexus-Git
git -C "$NEXUS_REPO" lfs pull
```

The NEXUS parquet files include:

- `data/corpus/indiccorp/kan_Knda_0000.parquet`
- `data/corpus/train-00000.parquet` (confirm its source and licence before use)

Audit both files; the command detects common text-column names and reports an
error with the available columns if it cannot choose safely:

```bash
prism audit \
  "$NEXUS_REPO/data/corpus/indiccorp/kan_Knda_0000.parquet" \
  "$NEXUS_REPO/data/corpus/train-00000.parquet" \
  --output data/audit.json
```

Prepare NFC-normalized text, remove exact duplicates across inputs, and make a
deterministic 90/5/5 document split:

```bash
prism prepare \
  "$NEXUS_REPO/data/corpus/indiccorp/kan_Knda_0000.parquet" \
  "$NEXUS_REPO/data/corpus/train-00000.parquet" \
  --output-dir data/processed
```

This version preserves ZWJ/ZWNJ and romanized or code-mixed content, and does
not claim near-duplicate removal. Those choices and source licences should be
reviewed before using or releasing the resulting model.

## Train tokenizer and model

SentencePiece Unigram with byte fallback is trained on the training split only:

```bash
prism train-tokenizer \
  --input data/processed/train.txt \
  --model-prefix artifacts/tokenizer/prism \
  --vocab-size 16000
```

Count the actual clean tokens with the trained tokenizer before fixing the
model size:

```bash
prism count-tokens \
  data/processed/train.txt data/processed/validation.txt data/processed/test.txt \
  --tokenizer artifacts/tokenizer/prism.model
```

Train the default PRISM-S model:

```bash
prism train \
  --data data/processed/train.txt \
  --tokenizer artifacts/tokenizer/prism.model \
  --output-dir artifacts/checkpoints \
  --max-steps 10000 \
  --batch-size 16 \
  --gradient-accumulation-steps 4
```

The training loop uses the 15% MLM objective (80% mask, 10% random token, 10%
unchanged), AdamW, warm-up/cosine decay, gradient clipping, automatic mixed
precision on CUDA, periodic resumable checkpoints and JSONL step metrics.
Checkpoint resume:

```bash
prism train --data data/processed/train.txt \
  --tokenizer artifacts/tokenizer/prism.model \
  --output-dir artifacts/checkpoints \
  --resume-from artifacts/checkpoints/checkpoint-500.pt
```

For a pooled contextual representation of a Kannada text:

```bash
prism encode \
  --checkpoint artifacts/checkpoints/checkpoint-10000.pt \
  --tokenizer artifacts/tokenizer/prism.model \
  --text "ಕನ್ನಡದಲ್ಲಿ ಒಂದು ವಾಕ್ಯ."
```

The command prints the mean-pooled final encoder state as a JSON vector.

For standalone contextual candidate scoring on CPU:

```bash
prism score \
  --checkpoint artifacts/checkpoints/checkpoint-10.pt \
  --tokenizer artifacts/tokenizer/prism.model \
  --context "ನಾನು ಶಾಲೆಗೆ" \
  --text "ಹೋದೆ"
```

The score is a masked pseudo-log-likelihood style ranking signal. It is not
proof of correct transliteration and must be combined with NEXUS phonetic
evidence. See `docs/PRISM_NEXUS_INTEGRATION.md`.

Evaluate MLM loss and token accuracy on a held-out text file:

```bash
prism evaluate \
  --checkpoint artifacts/checkpoints/checkpoint-10.pt \
  --tokenizer artifacts/tokenizer/prism.model \
  --data data/processed/train.txt
```

Check the implemented parameter totals with:

```bash
prism model-info --preset S
prism model-info --preset M
```

The validation and test splits are prepared for later evaluation; this initial
training command only performs MLM training and does not claim that the Phase 1
classification/NER gate has been passed.


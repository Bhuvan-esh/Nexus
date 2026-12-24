# PRISM Architecture

PRISM is an encoder-only Transformer for masked language modelling.

## Configuration

| Setting | PRISM-S | PRISM-M |
|---|---:|---:|
| Hidden size | 256 | 384 |
| Encoder layers | 4 | 6 |
| Attention heads | 4 | 6 |
| Feed-forward size | 1,024 | 1,536 |
| Maximum sequence | 512 | 512 |

The configured vocabulary size is supplied by the SentencePiece tokenizer. Existing checkpoints use a 300-piece vocabulary.

PRISM-S parameter counts at the existing vocabulary sizes are:

- 300 pieces: 3,434,928 parameters
- 16,000 pieces: 7,468,928 parameters

PRISM-M at 16,000 pieces: 17,152,768 parameters.

## Forward pass

1. Token embeddings plus learned absolute position embeddings.
2. Pre-LayerNorm multi-head scaled dot-product attention.
3. Residual connection and dropout.
4. Pre-LayerNorm feed-forward network with GELU.
5. Residual connection and dropout.
6. Final LayerNorm.
7. MLM projection, GELU, MLM LayerNorm.
8. Tied token embedding matrix with an independent vocabulary bias.

Padding is masked out of encoder attention. MLM labels use `-100` for positions excluded by padding or special-token masking.

## Checkpoint compatibility

Checkpoints store model state, optimizer state, scheduler state, step, model configuration, tokenizer path and seed. Loading uses `weights_only=True` for model-only loading and `weights_only=False` only for resumable training checkpoints.

# PRISM NEXUS Integration

## Interface

```python
from prism.scoring import PrismScorer

scorer = PrismScorer(
    "artifacts/checkpoints/checkpoint-10.pt",
    "artifacts/tokenizer/prism.model",
)

score = scorer.score_candidate("ನಾನು ಶಾಲೆಗೆ", "ಹೋದೆ")
ranked = scorer.score_candidates(
    "ನಾನು ಶಾಲೆಗೆ",
    ["ಹೋದೆ", "ಹೋದ", "ಹೋಗಿದೆ"],
)
```

The CLI equivalent is:

```bash
prism score \
  --checkpoint artifacts/checkpoints/checkpoint-10.pt \
  --tokenizer artifacts/tokenizer/prism.model \
  --context "ನಾನು ಶಾಲೆಗೆ" \
  --text "ಹೋದೆ"
```

## Scoring method

For a complete candidate sequence, PRISM masks each token position one at a time and sums the log probability assigned to the original token. Higher scores are better, but scores are sequence-length dependent and must be compared against similarly formed candidates.

The implementation does not modify model parameters during inference.

## Interpretation and limitations

- PRISM is a contextual ranking signal, not a transliteration engine.
- Scores do not prove phonetic correctness.
- A candidate should be combined with NEXUS phonetic evidence and any STAIR lexical evidence.
- The existing step-10 checkpoint is a 10-step smoke-test checkpoint, not a production-quality ranking model.
- Empty text raises `ValueError`; invalid candidate types raise `TypeError`.
- Kannada text is NFC-normalized and whitespace-collapsed before scoring.

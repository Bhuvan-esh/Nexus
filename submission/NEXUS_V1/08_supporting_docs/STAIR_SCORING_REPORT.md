# STAIR ranking reliability (Einstein → ಐನ್ಸೆನ್)

## Diagnosis

| Evidence | ಐನ್ಸೆನ್ (current output) | ಐನ್ಸ್ಟೈನ್ (expected) |
|---|---|---|
| Corpus gloss attestations for "Einstein" | 2 of 4 glosses (share 0.5) | 0 |
| STAIR confidence L | 0.45 + 0.5 × 0.5 × support(2) = **0.54** (tier `attested`) | – (not retrieved) |
| Corpus word frequency | **3** | **243** |
| Phonetic score P | 0 (STAIR-only candidate) | 1.0 (top phonetic candidate) |
| Fused score (β=0.8 L + 0.15 F·P + 0.05 X·P) | 0.8 × 0.54 = **0.43** | 0.15 × 1 × 1 + 0.05 × 0.10 ≈ **0.16** |

- **Attested confidence has a 0.45 floor and ignores how Kannada writers actually use a spelling.** Corpus usage reaches fusion only through F (weight 0.15) and the PRISM weight is 0.05, so a weakly attested spelling scores at least about 0.36 and can outscore any candidate that STAIR did not retrieve.
- **Weak evidence is common:** 7,614 of 12,175 attested spellings (63%) rest on a single gloss.

## Design (no per-word rules)

A support-aware discount was added to fusion, for attested entries only:

```
s = min(1, log(1+attestations)/log(1+20))            # attestation support
u = log(1+freq(spelling)) / log(1+max freq in pool)   # relative corpus usage
power:  L' = L · u^(β(1−s))        linear: L' = L · (s + (1−s)·u^β)
```

- β = 0 is the original behaviour.
- Strong attestations (s → 1) and spellings that are themselves the most used (u = 1) are unchanged, and verified and exonym entries are never touched. Valid attested spellings stay intact.
- A variant (`stair_support_min_p = 0.9`) compares usage only against phonetically plausible competitors, so a frequent unrelated word (CEAT → ಸೀಟ್ "seat") cannot discount evidence.

## Evaluation (no test/gold data)

* **Selection:** 3,000 unique train pairs with real contexts and real PRISM, scored
  **leave-one-out**. Each example's own gloss is removed from the attested counts (the
  lexicon keep rule is re-applied) and its own occurrence from the corpus frequency, because
  both lexicons were built from the train split. 1,355 of the 3,000 remain in-lexicon.
* **Confirmation:** the 395 dev production evaluations (held out), used once.
* **Rule, fixed before results:** select by train-LOO macro top-1. Adopt only if train-LOO
  top-1 gains ≥ 0.3 pp, macro is not lower, the bootstrap 95% lower bound is ≥ 0, and dev
  top-1 and macro are not lower.

| Config (train-LOO, n = 3,000) | Top-1 | Macro | +corr / −regr | Δ top-1 95% CI |
|---|---:|---:|---:|---|
| **β = 0 (production)** | **53.00%** | **54.76%** | – | – |
| power β 0.5 / 1 / 2 / 4 | 52.70 / 52.77 / 52.63 / 52.43 | 54.43 / 54.50 / 54.36 / 54.13 | +5/−14, +10/−17, +13/−24, +20/−37 | all ≤ 0 or spanning 0 |
| linear β 0.5 / 1 / 2 / 4 | 52.77 / 52.87 / 52.83 / 52.73 | 54.50 / 54.61 / 54.58 / 54.47 | +4/−11, +9/−13, +11/−16, +15/−23 | spanning 0 |
| linear, min_p 0.9, β 1 / 2 | 52.97 / 52.93 | 54.73 / 54.69 | +9/−10, +11/−13 | [−0.33, +0.23] pp |

Dev, for information only (not used for selection):
- linear, min_p 0.9, β 1: **75.95%** (vs 76.46%).
- power β 2: **75.70%** (+1 / −4; three of the four are repeated "spectrum" examples).

**Decision: not adopted.** No configuration improved silver-label accuracy. Production keeps
β = 0, and its output is unchanged (`test_production_behaviour_is_the_documented_limitation`).

## Why the silver metric cannot settle this

The evaluation labels and the STAIR lexicon are mined from the **same** corpus glosses, so
the metric rewards reproducing attested spellings, typos included.

Below is my review of all 22 non-neutral changes for linear β = 1
(`experiments/stair_support/linear_beta1_changes_train_loo.json`). This is an assistant
judgement, not human-verified:

* **Corrections (9):** about 8 are genuine improvements, e.g. Mercedes ಮರ್ಸಿಡಿಸ್, Brazil ಬ್ರೆಜಿಲ್, Sulphate ಸಲ್ಫೇಟ್, Distance ಡಿಸ್ಟೆನ್ಸ್, Siddiqui ಸಿದ್ದಿಕಿ, Amrit ಅಮೃತ, MSP ಎಂಎಸ್ಪಿ.
* **"Regressions" (13):**
  - about 8 have a typo or rare variant as the gold label, and the new output is the standard spelling: protected ಪ್ರೋಟೆಕ್ಟೆಡ್ (gold ಪ್ರೊಟೆಕ್ಷೆಡ್), consumption, epsilon ಎಪ್ಸಿಲಾನ್ (gold ಎಪ್ಪಿಲಾನ್), yield, handheld ಹ್ಯಾಂಡ್ಹೆಲ್ಡ್ (gold ಹ್ಯಾಂಡ್ಲೆಲ್ಸ್), Basrur ಬಸ್ರೂರು, classified, Lexus;
  - about 4 are genuine errors, where a frequent unrelated or inflected word wins: CEAT → ಸೀಟ್, broker → ಬ್ರೇಕರ್, LPX → ಪ್ಲೆಕ್ಸ್, American → ಅಮೆರಿಕದ;
  - 1 is a tie.

So the mechanism may well help in reality. It cannot be shown to with the data available,
and claiming it would be generalizing from anecdotes.

## Deliverables

* Code: `app/pipeline/postprocessor/fusion.py` (off by default), `eval/stair_support_eval.py`.
* Experimental config, **not adopted**: `experiments/stair_support/experimental_fusion_weights_stair_support.json` (power β = 2, the smallest setting that fixes Einstein while keeping Newton, Python, computer and Obama). Enable with `NEXUS_FUSION_WEIGHTS=<file>`.
* Results: `experiments/stair_support/stair_support_results.json`, `dev_and_examples_info_only.json`.
* Tests: `tests/test_stair_support.py`. They cover:
  - production unchanged;
  - mechanism guarantees: strong, most-used, verified and exonym entries never discounted; min_p guard;
  - Einstein fixed under the experimental config, with valid attestations kept.

## Recommended next step (needs a human)

Review the 22 changes listed above, plus about 100 randomly sampled train-LOO changes, with a
Kannada speaker, and label which output is correct. If the reviewed precision of the changes
is clearly above 50%, enable the experimental config. All the needed files are prepared.

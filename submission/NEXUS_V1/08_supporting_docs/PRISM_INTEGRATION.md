# PRISM integration and candidate fusion in NEXUS

This document describes how the three NEXUS engines work together, how PRISM
is connected, how fusion weights were obtained and how the system was
evaluated. Numbers in the *Results* section are copied from generated reports
(`eval/results/*.json`, `../PRISM/docs/PRISM_EVALUATION_REPORT.md`).

## 1. Request flow

```
text ──► NFC normalization ──► language/script detection ──► tokenizer
          (Kannada input is returned unchanged)              words · punctuation · URLs · numbers · Kannada
                                                                    │
       ┌────────────── pass 1, per Latin-script word ───────────────┤
       │  Engine 1 phonetic candidates  +  Engine 3 STAIR retrieval │
       │  provisional spelling = fusion without PRISM               │
       └────────────────────────────────────────────────────────────┘
       ┌────────────── pass 2, left to right ───────────────────────┐
       │  left context  = final Kannada of everything before        │
       │  right context = provisional Kannada of everything after   │
       │  Engine 2 PRISM scores the candidate pool in that context  │
       │  fusion  ─► spelling, alternatives, confidence, provenance │
       └────────────────────────────────────────────────────────────┘
                                   │
            reconstruction with the original spacing and punctuation
```

Code: `app/pipeline/orchestrator.py` (passes), `structural_intelligence/coordinator.py`
(engines per word), `postprocessor/fusion.py` (fusion).

## 2. The engines

**Engine 1 – phonetic** (`structural_intelligence/phonetic/`). Two readings
per word: the English reading (CMUdict → g2p-en → letter rules; alternative
CMUdict pronunciations kept, e.g. *read* → ರೀಡ್ / ರೆಡ್; phoneme-to-Kannada
conventions with variants) and an Indian-romanization reading for names and
Indian words (*Priya* → ಪ್ರಿಯ / ಪ್ರಿಯಾ, *Bhuvanesh* → ಭುವನೇಶ್). All-capital
tokens are also read letter by letter (*DNA* → ಡಿಎನ್ಎ). A CMUdict hit makes
the English reading more reliable; a miss (likely a name) favours the
romanized reading. Mapping conventions that were checked against
corpus-attested loanwords: vowel hiatus takes a glide (ಪ್ರಿಯ, not ಪ್ರೀಅ);
English /ʃ/ is ಶ word-initially and finally, ಷ medially and in *-tion*;
/ɛər/ is long (ಚೇರ್, ಶೇರ್).

**Engine 2 – PRISM** (`structural_intelligence/attention/prism_adapter.py`).
Loaded lazily once per process from `PRISM_HOME` (default `../PRISM`),
protected by a lock, with an LRU cache. It scores every candidate in the pool
by masked pseudo-log-likelihood in context. PRISM imports nothing from NEXUS.

**Engine 3 – STAIR** (`structural_intelligence/retrieval/`). Evidence tiers:
*verified* (team lexicon, ToC entities, adaptive-learning updates), *attested*
(spellings that appear as `<Kannada> (<English>)` glosses in the PRISM corpus
**train** split, with counts) and *exonym* (Bangalore → ಬೆಂಗಳೂರು, offered as an
alternative only, per the README's strict-phonetic policy). STAIR also
provides Kannada lexical information: a word-frequency lexicon (737,919 types,
count ≥ 3) of the same train split. Exact matching on the English word;
fuzzy matching by consonant skeleton only for words of 6+ letters with
verified or repeated evidence.

## 3. PRISM scoring method

For candidate *k* with tokens *t₁…tₙ* in `left + k + right`, PRISM masks the
candidate tokens and sums the log-probabilities of the original tokens:

* `word_l2r` (default): token *i* is masked together with the later tokens of
  the same word (Kauf & Ivanova, 2023), so the rest of a long word cannot give
  the masked piece away;
* `original`: only token *i* is masked (Salazar et al., 2020);
* `span`: all candidate tokens are masked at once.

Summed and mean (per-token) normalizations were both measured on the dev
split. The sum is used: well-formed conventional spellings are usually one or
two vocabulary pieces, while malformed spellings fragment into many pieces,
so the "length bias" of the sum is informative here and the mean discards it.
Scores are log-likelihood-style values, never probabilities.

Configuration: `PRISM_ENABLED`, `PRISM_HOME`, `PRISM_CHECKPOINT`,
`PRISM_TOKENIZER`, `PRISM_THREADS`, `PRISM_PLL_VARIANT`, `PRISM_NORMALIZATION`.

## 4. Fusion

$$\text{Score}(k) = \alpha P_k + \beta L_k + \delta F_k P_k + \gamma X_k P_k$$

| Feature | Engine | Definition |
|---|---|---|
| P | phonetic | phonetic score / best phonetic score; STAIR-only candidates get `factor × char-similarity` to the top phonetic candidates |
| L | STAIR | retrieval confidence (verified 0.95-0.98, attested 0.55-0.95 by support, exonym 0.55, fuzzy × 0.6) |
| F | STAIR | `log(1+count)/log(1+max count in pool)`; exonyms get 0 |
| X | PRISM | `exp((s - s_max)/T)` of the summed PLL `s` |

F and X are multiplied by P so that a frequent or fluent but phonetically
unrelated Kannada word cannot win. Missing engines drop out and the remaining
weights are renormalized. Ties: L, then P, then the text. The confidence is a
softmax over fused scores with a temperature fitted on dev (gold NLL).

Weights are tuned by `eval/fusion_eval.py tune` on the **dev** split only, by
grid search over the weight simplex (step 0.05), the PRISM temperature and the
STAIR-only factor. The objective is *macro* top-1 accuracy — the mean over dev
words inside and outside STAIR's lexicon — so the weights are not optimized
only for words STAIR already knows. Each ablation system is tuned the same way
on its own features. The selected weights and their provenance are stored in
`app/core/fusion_weights.json`.

## 5. Evaluation data

| Set | Source | Size | Use |
|---|---|---:|---|
| `eval/data/translit_dev.jsonl` | glosses in corpus *validation* documents | 395 | PRISM settings, fusion tuning |
| `eval/data/translit_test.jsonl` | glosses in corpus *test* documents | 455 | final report only |
| `eval/data/translit_train.jsonl` | glosses in corpus *train* documents | 18,604 | STAIR attested lexicon, optional PRISM fine-tuning |
| `eval/dataset.json` | team-authored references | 94 (87 single words) | final report only |

The dev/test sets are *silver*: human-written, automatically aligned and
filtered (consonant-skeleton match independent of the phonetic engine,
vowel-aware check for short words, case-suffix filter). A reviewed random
sample of 100 test pairs (`eval/data/translit_test_reviewed.jsonl`, reviewed
by Claude, not by a native speaker) found 93 correct, 6 incorrect (inflected
forms, misspelt source text) and 1 policy conflict (an exonym), i.e. an
estimated precision of about 93%.

Bias to keep in mind: the gold spelling of every mined example is, by
construction, a spelling that occurs in Kannada text, which favours
frequency-based evidence. The team gold set does not have this bias.

## 6. Results

See the generated reports; summarized in section 6 of
`../PRISM/docs/PRISM_EVALUATION_REPORT.md` and below once the final run is
complete.

## 7. Operating notes

* `GET /api/engines` shows PRISM availability, the checkpoint identity
  (step, tokenizer SHA-256, parameters), STAIR statistics and the active
  fusion weights with their provenance.
* With PRISM unavailable every response carries
  `prism-unavailable: <reason>` in `warnings` and `features.X = 0`.
* Re-tune after changing the checkpoint, STAIR data or engine code:
  `python eval/fusion_eval.py tune && python eval/fusion_eval.py report`.
* The response cache (`app/db/cache.py`) keys on text only; restart the
  server after replacing the checkpoint or weights.

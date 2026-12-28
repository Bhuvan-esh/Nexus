# NEXUS V1: Live Demo Guide (5–7 minutes)

Every output in this guide was produced by the real production pipeline (`POST /api/v1/transliterate`, PRISM step 9000) on
2026-12-26. The full dataset of 50 inputs, with evidence and an assessment for each, is in `demo/demo_dataset.csv` and `demo/demo_dataset.jsonl`. The raw API output is in
`demo/demo_raw_run.json`.

**Evidence labels used.** An *attested* spelling (e.g. “131×”) occurs as a `<Kannada> (<English>)` gloss in the PRISM corpus train split,
which is human-written Kannada text. *Team lexicon* means it is in STAIR's curated list (tier `verified`). *Unverified* means there is no independent evidence.
No spelling in this guide has been checked by a Kannada language expert, so call outputs “attested” or “plausible”, not “verified correct”.

---

## 0. Setup (before the examiners arrive)

```bash
# Terminal 1: backend
cd ~/Desktop/Nexus-main && source .venv/bin/activate
export PRISM_HOME=~/Desktop/PRISM NLTK_DATA=~/nltk_data
python scripts/check_env.py                 # must print "environment OK"
uvicorn app.main:app --host 127.0.0.1 --port 8000
# wait for "Engines warmed up"

# Terminal 2: frontend
cd ~/Desktop/Nexus-main/frontend && npm run dev     # http://localhost:5173

# Terminal 3: sanity check
curl -s localhost:8000/api/v1/health/ready           # "ready": true, prism available, step 9000
```
Open `http://127.0.0.1:8000/docs` in a second browser tab as a backup. If the UI fails, run the same inputs there.
Send one warm-up request before the demo starts (the first one takes about 2 s).

---

## 1. Presentation script (≈ 6 minutes)

**[0:00–0:45] Introduction and problem**
> “Good morning. Our project is NEXUS, an English-to-Kannada *transliteration* system. Transliteration means writing the
> *sound* of an English word in Kannada script. ‘Computer’ becomes ಕಂಪ್ಯೂಟರ್, not a Kannada word that means computer.
> It is hard because English spelling is irregular. ‘Know’ has a silent k, ‘ph’ sounds like f, and names follow no rules. Kannada,
> on the other hand, is written almost exactly as it is pronounced.”

**[0:45–2:00] Architecture**
> “NEXUS uses three engines. Engine 1, **Phonetic**, converts English spelling to sounds using the CMU pronouncing dictionary,
> the g2p-en model and rules, and then maps the sounds to Kannada letters. It also reads Indian names and acronyms.
> Engine 3, **STAIR**, looks up spellings that real Kannada writers have used. We mined 11,367 English words from the corpus, from places where
> Kannada text puts the English word in brackets. It also knows how often each Kannada spelling occurs.
> Engine 2, **PRISM**, is a Kannada language model that *we trained from scratch*: 7.47 million parameters, 4 Transformer layers,
> trained on 109 million tokens of Kannada Wikipedia and AI4Bharat Sangraha text, on a laptop CPU. PRISM never generates spellings.
> It scores the candidates inside the sentence and asks which spelling reads like natural Kannada here.
> A fusion formula, with weights tuned on development data only, combines the three scores and gives a confidence value.”

**[2:00–4:30] Live walkthrough** (in the frontend's Chat or Lab page; open the token inspector for 1–2 words)

> **Where to type each row.** The frontend opens directly, with no login. Its chat box accepts **Latin-script text only** and rejects any
> input containing Kannada characters ("NEXUS accepts English text in Latin script only"). Type rows 1–3 and 6–9 in the **frontend**.
> Rows 4, 5 and 10 contain Kannada, so run them in the **API docs page** (http://127.0.0.1:8000/docs → `POST /api/v1/transliterate` → *Try it out*)
> and show `primary_output` and the `words` provenance there.

| # | Type this | Expected output | What to say |
|---|---|---|---|
| 1 | `Computer science` | ಕಂಪ್ಯೂಟರ್ ಸೈನ್ಸ್ (high) | Basic case. All three engines agree. |
| 2 | `Rahul` → `Bhuvanesh` | ರಾಹುಲ್ · ಭುವನೇಶ್ | Indian names. Rahul is attested 131 times in the corpus. Bhuvanesh comes from the team lexicon and the romanization reader. |
| 3 | `ISRO, NASA ಮತ್ತು DNA` | ಇಸ್ರೋ, ನಾಸಾ ಮತ್ತು ಡಿಎನ್ಎ | Acronyms: ISRO is read as a word, DNA letter by letter, the same as Kannada usage. |
| 4 | **(API docs)** `ನಾನು laptop ಮತ್ತು mobile ಖರೀದಿಸಿದೆ` | ನಾನು ಲ್ಯಾಪ್ಟಾಪ್ ಮತ್ತು ಮೊಬೈಲ್ ಖರೀದಿಸಿದೆ | Mixed text: only the English words change, and the Kannada text stays byte for byte. |
| 5 | **(API docs)** `Googleನಲ್ಲಿ Rahulನ Facebookಗೆ` | ಗೂಗಲ್‌ನಲ್ಲಿ ರಾಹುಲ್‌ನ ಫೇಸ್ಬುಕ್‌ಗೆ | English word plus a Kannada suffix. A ZWNJ stops a wrong conjunct from forming. |
| 6 | `Visit https://example.com or mail me@example.org at 10:30` | ವಿಸಿಟ್ https://example.com ಆರ್ ಮೇಲ್ me@example.org ಅಟ್ 10:30 | URLs, e-mails and numbers are protected and left unchanged. |
| 7 | `software`, `algorithm`, `oxygen` | ಸಾಫ್ಟ್ವೇರ್ · ಅಲ್ಗಾರಿದಮ್ · ಆಕ್ಸಿಜನ್ | **STAIR evidence.** Open the inspector: source `stair`, tier `attested`, evidence count. |
| 8 | `blockchain`, `chlorophyll` | ಬ್ಲಾಕ್ಚೇನ್ · ಕ್ಲೋರೋಫಿಲ್ (medium) | **Out-of-lexicon.** STAIR has no entry, so only Phonetic + PRISM decide. Confidence is lower, and the system says so. |
| 9 | `Mendel` | ಮೆಂಡಲ್ (low, alternative ಮೆಂಡೆಲ್) | Without context, the system is unsure. |
| 10 | **(API docs)** `ಆನುವಂಶಿಕತೆಯ ತತ್ವಗಳನ್ನು ಕಂಡುಹಿಡಿಯಲು Mendel ಬಟಾಣಿ ಸಸ್ಯಗಳೊಂದಿಗೆ ಕೆಲಸ ಮಾಡಿದರು` | … ಮೆಂಡೆಲ್ … | **PRISM context.** In a genetics sentence, PRISM changes the choice to ಮೆಂಡೆಲ್, the spelling the corpus uses. |
| 11 *(optional)* | `Lakshmi` | ಲಕ್ಷ್ಮಿ (medium), alternative ಲಕ್ಷ್ಮೀ | Both spellings are common (attested 5× and 10×). The UI shows the alternative instead of pretending to be certain. |

**[4:30–5:30] Evaluation results**
> “We evaluated on two sets mined from real Kannada sentences. On the **development set** (395 words, used to tune the weights),
> top-1 accuracy is 76.5%. On the **held-out test set** (455 words that we evaluated exactly once, after freezing everything),
> top-1 is **76.9%**, top-3 is 83.3% and MRR is 0.80. Words that STAIR knows are 88.7% correct; unseen words are 39.4% correct.
> PRISM's effect is modest and we report it honestly. On dev it added 2 points of top-1. On the held-out test it did not change top-1,
> but it lowered the character error rate from 8.2% to 7.6%, so its wrong answers were closer to the right spelling.
> All 273 automated tests pass.”

**[5:30–6:15] Limitations and close**
> “Limitations: our reference labels come from the corpus and are not expert-checked, so some ‘errors’ are acceptable variants.
> For 16% of words none of our engines generates the right spelling. STAIR can copy a rare or wrong spelling from the corpus. For example, Einstein
> comes out as ಐನ್ಸೆನ್, because a rare attested spelling outweighs the phonetic one. Next steps would be expert-reviewed labels, a neural
> candidate generator and a larger PRISM trained on a GPU. Thank you.”

---

## 2. Inputs to AVOID live (known failures; explain them if asked)

| Input | Output | Why |
|---|---|---|
| Einstein | ಐನ್ಸೆನ್ (expected ಐನ್ಸ್ಟೈನ್) | STAIR has one attested spelling (ಐನ್ಸೆನ್, 2 glosses, corpus frequency 3). It gets L = 0.54, which weighted by β = 0.8 gives 0.43. The phonetic spelling ಐನ್ಸ್ಟೈನ್ has P = 1, F = 1 (frequency 243) and X = 1, but because α = 0 it scores only 0.15 + 0.05 = 0.20. The attested confidence ignores how often a spelling is used. A fix was tested in v1.0 (support-aware STAIR) but not adopted, because it did not improve the silver-label metric. |
| hydrogen | ಹೈಡೋಜನ್ (missing ರ) | The corpus has this misspelling 8 times, and STAIR trusts it. |
| hospital | ಆಸ್ಪತ್ರೆ | This is the Kannada *word* for hospital, so it is a translation. Corpus glosses pair the two. |
| TensorFlow, Kubernetes | ಟೆನ್ಸರ್ಲೋಫ್, ಕಬರ್ನಟ್ಸ್ | The CamelCase compound and the unseen foreign word are read incorrectly. |
| Mysore vs Bangalore | ಮೈಸೂರು vs ಬ್ಯಾಂಗಲೋರ್ | The exonym policy is inconsistent: STAIR marks Mysore as an exonym, while Bangalore follows the strict-phonetic policy. |
| Delhi | ದೆಹಲಿ (low) | Two common forms (ದೆಹಲಿ / ಡೆಲ್ಲಿ). |
| namaskara neevu hegiddira | … ಹೇಗಿದ್ದಿರ (low) | Romanised Kannada is outside the main scope; vowel length is ambiguous. |

---

## 3. Key numbers (for slides)

| | Development (395) | **Held-out test (455)** |
|---|---:|---:|
| Top-1 | 76.46% | **76.92%** (95% CI 73.0–80.9%) |
| Top-3 / Top-5 | 82.03% / 82.03% | **83.30% / 83.96%** |
| MRR | 0.790 | **0.801** |
| In-lexicon / out-of-lexicon top-1 | 89.6% / 41.1% | **88.7% / 39.4%** |
| PRISM effect on top-1 | +2.03 pts | **+0.00 pts** (CER 8.17% → 7.56%) |
| Candidate coverage (ceiling) | 82.0% | 84.4% |

PRISM: 7,468,928 parameters · 4 layers · hidden 256 · 4 heads · SentencePiece 16k · 109.6 M training tokens · 9,000 steps · CPU ·
validation perplexity 58.3. Latency on the test run: P50 124 ms, P95 464 ms per sentence (CPU). Tests: 273 passed + 111 subtests.

---

## 4. Likely examiner questions

**Q: What is the difference between transliteration and translation?**
Transliteration keeps the sound and changes the script (Hello → ಹಲೋ). Translation changes the meaning into Kannada words (Hello → ನಮಸ್ಕಾರ). NEXUS does transliteration only.
One known leak is `hospital → ಆಸ್ಪತ್ರೆ`, which comes from corpus glosses. We document it as a limitation.

**Q: Why train your own language model instead of using IndicBERT or mBERT?**
We needed a small Kannada-only model that runs on a laptop CPU and that we fully control: our own data cleaning, tokenizer and splits, so there is no
leakage into our evaluation. Training from scratch also shows the complete pipeline: corpus preparation, tokenizer, MLM pre-training and evaluation.
A pre-trained multilingual model might score better, and we list that as future comparison work. We have not measured it.

**Q: How does PRISM score a candidate?**
With masked pseudo-log-likelihood. The candidate is placed in the Kannada sentence, each of its sub-word tokens is masked in turn, and
the model's log-probabilities of the true tokens are summed. A higher sum means the spelling looks more natural in that context.

**Q: Did PRISM actually help?**
On dev: +2.03 points top-1, with 6 corrections and 0 regressions (McNemar p = 0.031). On the held-out test: 0 change in top-1 and 0 regressions, but a lower CER
(8.17% → 7.56%), and 14 of the 22 outputs it changed moved closer to the reference. So PRISM helps with near-misses, but its exact-match gain did not
carry over to the test set. Its weight is small (γ = 0.05) because STAIR evidence is stronger when it exists.

**Q: Why is the phonetic weight α = 0? Does that mean phonetics is not used?**
Phonetics is used as a *gate*: the frequency and PRISM scores are multiplied by P. A fluent or frequent Kannada word that does not sound like the English
word therefore cannot win. The weight search on dev found additive α = 0 best. The phonetic engine also generates most candidates for unseen words.

**Q: How did you avoid overfitting to the test set?**
The fusion weights were tuned on dev only. The STAIR lexicon was built from the train split only. Splits are by document, with leakage removal. The evaluation
scripts refuse to read test files, and the final test was run exactly once through a wrapper that first checks frozen hashes and then locks itself.
The test accuracy (76.9%) is close to dev (76.5%), so there is no sign of overfitting.

**Q: Where do your labels come from? Are they correct?**
They are mined automatically from Kannada sentences that gloss an English word in brackets. They are silver labels. During error analysis, 24 of the 395 dev labels were flagged as
questionable (corrupted characters, case endings, translations, acceptable variants). We prepared a review sheet for them, but no expert has reviewed it yet.
The overall noise rate has not been measured.

**Q: Why do 16% of the test words fail even with perfect ranking?**
For those words, none of the engines produces the reference spelling. Typical causes are vowel-length or ಶ/ಷ variants, non-English foreign names (Spanish, Russian)
read with English rules, and noisy labels. A neural character-level generator is the planned fix.

**Q: How fast is it? Can it scale?**
About 124 ms median per sentence on a laptop CPU, and about 6 requests/second per process. Inference is CPU-bound. More workers would need more RAM
(each loads the model). A GPU or INT8 quantisation would be the next step.

**Q: What happens if PRISM fails to load?**
NEXUS keeps working with Phonetic + STAIR. The fusion weights are renormalised, and every response carries a `prism-unavailable` warning. With
`PRISM_REQUIRED=1`, the readiness probe reports 503 instead.

**Q: How do you handle user corrections?**
Corrections go to a quarantine buffer. A 3-gate validation (Kannada script validity, phonetic similarity, repeated agreement) runs before
anything is added to the STAIR lexicon. Nothing is learned directly from a single user.

**Q: What is novel here?**
The combination: phonetic generation, retrieval of real-world attested spellings, and a self-trained Kannada MLM used only as a contextual
scorer, all combined with a phonetically gated fusion and calibrated confidence. Every decision carries its provenance, which the UI shows per word.

# Missing-candidate analysis and error taxonomy

Data: `eval/data/translit_dev.jsonl` (395 examples, 313 English types) for the
81 dev misses; a fixed random sample of 3,000 unique train pairs
(`translit_train.jsonl`, seed 13) for rule development. Rules were designed
and their settings chosen **on train only**; dev was measured once.

Tool: `eval/candidate_analysis.py` (production candidate generation;
automatic categories by neutralization), `eval/tune_candidates.py` (train sweep).

## 1. Manual review of the 81 dev misses (57 English words)

| Class | Examples | Share | Fixable by a transliterator? |
|---|---:|---:|---|
| English technical/scientific terms: spelling pronunciation of reduced vowels, Indian conventions for vowel length and consonants (photometer, phenotype(s), genotype, allele, gamete, anaphase, metaphase, meiosis, transition, rotational, diatomic, Mendelian, Ganymede, Punnett, deuterium, Scutum, Arcturus, ...) | 48 | 59% | Partly: spelling reading recovers some; many need conventions that differ word by word (ಮಿಯೋಸಿಸ್, ಆಲೀಲ್, ಗ್ಯಾಮೆಟ್) |
| Indian and other names/places: vowel length, retroflex ಣ, final vowel, Bengali b/v (Ayog, Nasrin, Navada, Shoaib, Hunasuru, Mohan, Sandur, Bhabanipur, Channarayapattana, Narayanaguru, Fernandez, Sei, Sob, conte) | 16 | 20% | Partly: final-vowel option and spelling reading recover Ayog, Mohan; long vowels/retroflexes are not predictable from spelling |
| Silver-label noise: typos in the corpus gloss (Australia → ಆಸ್ಪ್ರೇಲಿಯಾ, Petersburg → ಪೀಟರ್ಸ್ಬಗ್, encoding → ಎನ್ನೋಡಿಂಗ್, Schrodinger → ಪ್ರೋಡಿಂಗರ್, monoxide → ಮಾನಾಕೈಡ್, Philostratus → ಫಿಲಸ್ಟೇಟಸ್, Fintech → ಫೀನ್ಟೆಕ್) | 7 | 9% | No (the label is wrong) |
| Not a transliteration of the word (Range → ಶ್ರೇಣಿಗೆ translation; spondylosis → ಸ್ಪಾಂಡಿಲೈಟಿಸ್ different word; Ondhokar → ಅಂಥಕಾರ್; Marchen → ಮೆರ್ಕನ್) | 7 | 9% | No (NEXUS must not translate) |
| Gold carries a Kannada case suffix (ಡಾರ್ವಿನಿಸಂನ, ವಾರಣಾಸಿಯ, ಬಾಗಲಕೋಟೆಯ) | 3 | 4% | No (the input word has no suffix) |
| **Total** | **81** | 100% | **at most ~64 (79%) are in principle reachable** |

So about 17 of the 81 misses (21%) can never be fixed by candidate generation:
they are label noise, translations or inflected forms. That caps achievable
dev coverage at roughly 95.7%.

## 2. Automatic taxonomy (neutralization that makes a candidate equal to the gold)

Pool misses on dev (gold absent from phonetic ∪ STAIR candidates):

| Category | Before (81) | After (71) |
|---|---:|---:|
| other (several differences, label noise, translation) | 36 | 29 |
| vowel_length | 21 | 20 |
| vowel_quality (reduced vowels / spelling pronunciation) | 7 | 10 |
| final_vowel | 3 | 0 |
| inflected_gold | 3 | 3 |
| sibilant_z | 3 | 3 |
| vowels_and_consonant_place | 3 | 0 |
| length_and_place | 2 | 3 |
| ya_phala | 2 | 2 |
| anusvara_nasal | 1 | 1 |

Categories can *grow* after the change (vowel_quality 7 → 10): a miss that
was "other" can become a near-miss once a closer candidate exists. The counts
describe the nearest candidate, not a fixed property of the word.

Train sample (phonetic engine only, 3,000 pairs): the largest single classes were
vowel_length (230), vowel_quality (106) and final_vowel (77). The final-vowel
class fell from 77 to 32 after the change.

## 3. Changes implemented (justified by the taxonomy)

1. **Spelling-informed English reading** (`phonetic/spelling_reading.py`): aligns
   written vowel groups with the G2P vowel phonemes (silent final *e*, hiatus
   splitting) and restores reduced vowels (AH0/IH0, unstressed ER after a written *a*)
   to the written vowel. It also reads a written *s* as ಸ, adds a variant that reads
   a written *o* as ೋ, and adds a variant that lengthens only a word-final *-a*.
   Score factor 0.93 / 0.90 / 0.93 relative to the G2P reading. The data
   was insensitive to the factor between 0.85 and 1.0.
2. **Kannada vowel-final option** for romanized Indian words
   (`indic_romanization.py`): a word-final consonant may take the inherent *-a*
   (penalty 1.3) or, after *r/l*, *-u* (penalty 1.5). Virama stays the default.

Rejected on train: raising the romanization beam from 8 to 10 (+0.8 candidates
per word for +0.1 pp proxy top-1, which is candidate explosion).

No dictionary entries were added; no lexical data was created or changed.

## 4. Measured effect

| Metric | Dev before | Dev after | Train before | Train after |
|---|---:|---:|---:|---:|
| Candidate recall (pool) | 79.49% | **82.03%** | 97.03% | 97.17% |
| Phonetic-engine recall | 57.22% | **62.78%** | 51.30% | 53.47% |
| Phonetic recall in PRISM-scored top 7 | 54.18% | 58.73% | 47.67% | 49.20% |
| Out-of-lexicon pool recall | 42.06% | **48.60%** | n/a | n/a |
| Mean phonetic candidates | 9.15 | 10.02 | 9.79 | 10.13 |
| OOV-proxy top-1 (train, attested lexicon off) | n/a | n/a | 39.70% | **41.80%** |

Dev pool: 10 examples recovered (Ayog, phenotypes ×2, phenotype ×3, metaphase ×2,
Mohan, Ganymede) and 0 lost. Phonetic engine: 24 recovered and 2 lost (Taslima,
Rajkumar; both still covered by STAIR).

Per-word top-1 on dev (fusion, PRISM on) changed by +5 examples with 0 losses,
but all 5 are one word family (phenotype/phenotypes). The broader evidence is
recall and the 3,000-pair train proxy.

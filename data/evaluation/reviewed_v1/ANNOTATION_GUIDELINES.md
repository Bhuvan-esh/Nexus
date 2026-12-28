# Annotation guidelines: reviewed development labels (reviewed_v1)

These guidelines are for a **Kannada-language reviewer** deciding the entries in `review_sheet.csv` / `annotations.jsonl`.
The entries were proposed by an automated analysis (an AI assistant), not by a Kannada speaker. Every proposal is a question, not a decision.

## 1. Principles
1. **The original data is never edited.** `eval/data/translit_dev.jsonl` stays byte-identical. Decisions live only in this annotation layer, and the original English and Kannada labels are copied into each entry unchanged.
2. **The task being labelled is transliteration.** The label is how the English (Latin-script) token *as written in the sentence* is spelled in Kannada script. It is not a translation and not an inflected form of the word.
3. **One preferred spelling, optional accepted variants.** `preferred_spelling` is the form the reviewer would write. `accepted_variants` are other spellings that educated Kannada writers use for this word and that should not count as errors.
4. **Strict scoring stays primary.** The original labels are still scored. The reviewed layer adds a second, reviewed metric, and excluded examples are reported separately, never silently dropped.
5. **When unsure, do not decide.** Use `needs_discussion` and write the doubt in the notes. An uncertain "approved" is worse than an open question.

## 2. Evidence rules
* **Corpus frequency never decides validity.** The counts in `evidence.corpus_frequency` show how often a string occurs in the web corpus. That corpus also contains systematic character corruption: the corrupted ಆಸ್ಪ್ರೇಲಿಯಾ occurs 116 times. A frequent spelling can be wrong, and a rare spelling can be correct.
* **STAIR attestations are not verified.** `stair_attested_spellings_for_english` are spellings written next to the English word in the corpus, with counts. They come from the same corpus and can contain the same errors (e.g. ಮಾನಾಕ್ಸೆಡ್).
* **No invented spellings.** Every spelling recorded as preferred or accepted must cite where it comes from:
  - `original_label`
  - `system_output_A`
  - `generated_candidate`
  - `stair_attested`
  - `dev_gold:<id>`
  - for a spelling the reviewer supplies, `expert:<reference>`, e.g. `expert:Kannada Sahitya Parishat dictionary`, `expert:Prajavani style`, or `expert:reviewer judgement (name)`.

  `validate_annotations.py` checks every machine-checkable citation.
* Use **sentence context** (shown in the sheet) to understand which word or name is meant.

## 3. Short and long vowels (ಿ/ೀ, ು/ೂ, ೆ/ೇ, ೊ/ೋ)
* English has no phonemic vowel length matching Kannada's, so loanwords often appear with both lengths (ಆಡಿಯೊ / ಆಡಿಯೋ, ಐಸೊಟೋಪಿಕ್ / ಐಸೋಟೋಪಿಕ್, ಕಂಡೀಷನಿಂಗ್ / ಕಂಡಿಷನಿಂಗ್).
* **Accept a length variant** only if you would accept it in edited Kannada text (newspaper or textbook) for this word. Do not accept a length difference just because both are understandable.
* If one length is clearly the established spelling and the other is a typo or non-standard, keep only the established one. If the original label is the non-standard one, set its status to `uncertain` or the appropriate invalid status and give the preferred spelling (example: Fintech ಫೀನ್ಟೆಕ್ vs ಫಿನ್ಟೆಕ್).
* For **personal names**, length can carry meaning. Prefer the person's established Kannada spelling if known.

## 4. Kannada orthographic variants
Accept only variants that are real, established conventions. Typical cases:

| Variant type | Example in this set | Guidance |
|---|---|---|
| final virama vs inherent final a | ಮೋಹನ್ / ಮೋಹನ | Both are common for names. Accept both unless the context or the person's own usage fixes one. |
| ya-glide for English /æ/ | ಪ್ಲ್ಯಾನ್ / ಪ್ಲಾನ್ | Both conventions exist for English loans. Accept both if both are used in edited text for this word. |
| anusvara vs nasal + virama | ಡಾರ್ವಿನಿಸಂ / ಡಾರ್ವಿನಿಸಮ್ | Decide per word. Record the decision in the notes so it can be applied consistently. |
| ಶ / ಷ, dental / retroflex in English loans | (not in this set) | Accept only if both are attested in edited text. Do not accept a change of consonant that changes the word. |

* **Zero-width joiners/non-joiners (ZWNJ/ZWJ)** are ignored by the scorer and need no decision.
* A variant that changes a consonant, adds or removes a syllable, or produces a different word (rotational → ರಾಷನಲ್ "rational") is **not** an orthographic variant.

## 5. Kannada case endings
* If the English token carries no case marker but the Kannada label includes a case ending, the label is **`invalid_case_ending`**. Examples: genitive -ಯ / -ನ / -ದ, dative -ಗೆ / -ಕ್ಕೆ, locative -ಅಲ್ಲಿ.
  - ಬಾಗಲಕೋಟೆಯ → ಬಾಗಲಕೋಟೆ
  - ವಾರಣಾಸಿಯ → ವಾರಣಾಸಿ
  - ಡಾರ್ವಿನಿಸಂನ → ಡಾರ್ವಿನಿಸಂ
* The preferred spelling is the **base (nominative) form** as it would be written alone.
* Do not confuse a case ending with a word-final vowel that belongs to the base form. Kannada place names often end in -ು (ಸಂಡೂರು, ಹುಣಸೂರು), and that vowel is part of the name.
* If the English token itself carries a possessive or plural marker ("Bagalkote's"), record that in the notes and decide whether the example belongs in a word-level transliteration set at all.

## 6. Translations versus phonetic transliterations
* If the Kannada label is a **Kannada word with the same meaning** rather than a rendering of the English sounds, it is `invalid_translation` (Range → ಶ್ರೇಣಿಗೆ, "range/series" + dative).
* If the label transliterates a **different English word** (spondylosis labelled as ಸ್ಪಾಂಡಿಲೈಟಿಸ್ "spondylitis"), it is `invalid_different_word`.
* For both, choose one:
  1. `exclude_from_metric = yes`: the example is reported separately and not scored. This is the default if you are unsure.
  2. Supply a transliteration as the preferred spelling, with a source.
* The dev field `skeleton_similarity` < 1 is a hint, not proof.

## 7. Corrupted characters
The corpus went through legacy-font to Unicode conversion, which produces recognisable errors:

| Pattern | Example (original → expected sound) |
|---|---|
| ಟ → ಪ | ಆಸ್ಪ್ರೇಲಿಯಾ (Australia, /str/) |
| ಶ → ಪ | ಪ್ರೋಡಿಂಗರ್ (Schrödinger, /ʃr/) |
| ಕ → ನ | ಎನ್ನೋಡಿಂಗ್ (encoding, /nk/) |
| dropped ರ್ / ್ರ / ್ಸ | ಪೀಟರ್ಸ್ಬಗ್ (-burg), ಫಿಲಸ್ಟೇಟಸ್ (-stratus), ಮಾನಾಕೈಡ್ (monoxide) |

* Mark `invalid_corrupted_characters` only if the original **cannot be a real spelling of the token**, i.e. it contains sounds the English word does not have, or lacks sounds it has, in a way no Kannada convention explains.
* Supply the correct spelling as preferred, with a source. If no observed spelling is right, use `expert:<reference>`. If you cannot decide, use `needs_discussion`.
* Never "repair" a label by analogy alone. The repair must be a spelling you would write.

## 8. Indian names and regional spellings
* **Person names:** prefer the person's own or most established Kannada spelling (ಮೋಹನ / ಮೋಹನ್). Accept common variants if the person is not identifiable.
* **Place names in Karnataka:** prefer the official or established Kannada name (ಬಾಗಲಕೋಟೆ, ಸಂಡೂರು, ಹುಣಸೂರು), including long vowels, retroflex consonants and final -ು that romanizations omit.
* **Places outside Karnataka:** prefer the established Kannada spelling (ವಾರಣಾಸಿ). If two are established (ವಾರಾಣಸಿ is also attested), they may both be accepted. Say which is preferred.
* **Bengali / other regional romanizations** (Dwikhondito, Sob, Ondhokar, Sei): Bengali writes /ɔ/ as "o" and /b/ for Sanskrit /v/. These need a reviewer familiar with the source language. Mark `needs_discussion` if no such reviewer is available.
* **Muslim, Christian and foreign personal names** (Shoaib, Fernandez): accept the variants used for that name in Kannada media. Do not infer from English pronunciation alone.

## 9. Fields, status values and workflow
**Original-label status** (`original_label_status`):
`valid` · `uncertain` · `invalid_corrupted_characters` · `invalid_case_ending` · `invalid_translation` · `invalid_different_word`

**Action** (proposals): `keep_original` · `add_accepted_variant` · `replace_preferred` · `exclude_from_transliteration_metric` · `unresolved`

**Reviewer status** (`reviewer_status`): `pending_expert_review` (initial) · `approved` (proposal accepted as is) · `approved_with_changes` (reviewer's own values) · `rejected` (proposal rejected; original label stands) · `needs_discussion`

Workflow:
1. The reviewer fills the `REVIEWER_*` columns of `review_sheet.csv`. Proposals are shown but must not be accepted without checking. Ideally a second reviewer independently labels the same entries, and disagreements go to `needs_discussion`.
2. A maintainer copies the decisions into the `reviewed` block of `annotations.jsonl`:
   - `original_label_status`
   - `preferred_spelling` as `{"spelling", "sources"}`
   - `accepted_variants` as a list of `{"spelling", "sources"}`
   - `correction_reason`
   - `exclude_from_metric`

   The maintainer also sets `reviewer_status` and `reviewer.name/date/notes`.
3. Append one line per decision to `CHANGELOG.md` under "Reviewer decisions". Never edit the proposal rows.
4. Run `validate_annotations.py`; it must report no integrity errors.
5. The layer counts as **validated only when every entry is approved or approved_with_changes by a named reviewer** (the validator prints `validated: true`). Until then, metrics computed with it must be labelled "unreviewed proposals".
6. Once validated, `reviewed_v1` is frozen. Later changes go into a new directory `reviewed_v2` with its own change log.

# reviewed_v1: reviewed annotation layer for the NEXUS development set

**Status: PROPOSED, NOT VALIDATED.** 24 of 24 entries are `pending_expert_review`, and no Kannada-language reviewer has approved any entry yet.
Do not report metrics computed with this layer as "reviewed" until `validate_annotations.py` prints `"validated": true`.

## What this is
A separate, versioned annotation file for 24 questionable labels in `eval/data/translit_dev.jsonl`
(sha256 `6b7cf618…`, 395 examples). The dev file is **not modified**. Each entry copies the original English and
Kannada labels and adds proposed and, later, reviewed decisions. The entries come from the step-9000 error analysis
(`~/Desktop/PRISM/artifacts/eval/prism-s-v1/fusion_step9000_baseline/run_20261225T224307/error_analysis/`).

## The 24 entries
| Group | Entries | Proposed action |
|---|---|---|
| Corrupted characters | 6: Australia, encoding, Petersburg, Schrodinger → proposed spelling; monoxide, Philostratus → **unresolved** | 4 `replace_preferred`, 2 `unresolved` |
| Case ending in label | 3: Bagalkote, Varanasi, Darwinism (ಡಾರ್ವಿನಿಸಂನ) | 3 `replace_preferred` (base form) |
| Translation / different word | 3: Range, spondylosis ×2 | 3 `exclude_from_transliteration_metric` (transliteration unresolved) |
| Possible accepted variant | 12: Audio, Conditioning, Dwikhondito, Fernandez, Fintech, isotopic, rotational ×3, Shoaib, Mohan, Plan | 12 `add_accepted_variant` (original kept as preferred) |

Notes:
* **Correction to the error analysis:** in 9 of the 12 variant entries, the system output is the proposed variant. For **rotational ×3**, the variant ರೋಟೇಷನಲ್ is only a generated candidate. The system output ರಾಷನಲ್ ("rational") is wrong and stays wrong under the proposal.
* Darwinism (ಡಾರ್ವಿನಿಸಂನ): the system output ಡಾರ್ವಿನಿಸಮ್ is not the proposed spelling, so it stays wrong unless the reviewer accepts it.
* Fintech: the original ಫೀನ್ಟೆಕ್ is marked `uncertain`; the reviewer decides which spelling is preferred.

## Files
| File | Purpose |
|---|---|
| `annotations.jsonl` | the annotation layer (24 entries; schema below) |
| `review_sheet.csv` | the same entries for the reviewer, with empty `REVIEWER_*` columns to fill in |
| `ANNOTATION_GUIDELINES.md` | how to decide: vowel length, orthographic variants, case endings, translation vs transliteration, corrupted characters, Indian names; status values; workflow |
| `CHANGELOG.md` | every proposed change with its justification; reviewer decisions are appended here |
| `build_annotations.py` | generates the files above from the sources (read only; refuses to overwrite) |
| `validate_annotations.py` | integrity checks: originals match the dev file, every cited source contains the spelling, reviewed fields only with approval, validation status |
| `SOURCES.sha256` | SHA-256 of every input used to build the layer |

## Entry schema (`annotations.jsonl`)
```
annotation_id, dataset_version, dev_id, source{file,line}
original_english, original_kannada          # copied unchanged from translit_dev.jsonl
gloss_phrase, context_left, context_right, skeleton_similarity
issue_type (invalid_gold | acceptable_variant), issue_subtype
system_output_A                              # step-9000 production output
proposed{original_label_status, action, preferred_spelling, preferred_spelling_sources[],
         accepted_variants[{spelling, sources[]}], correction_reason, system_output_A_matches_proposal}
evidence{stair_attested_spellings_for_english, corpus_frequency (informational only), generated_candidates_reference}
related_dev_examples[], requires_kannada_expert (true for all), expert_questions[]
reviewed{original_label_status, preferred_spelling, accepted_variants, correction_reason, exclude_from_metric}   # null until review
reviewer_status (pending_expert_review | approved | approved_with_changes | rejected | needs_discussion)
reviewer{name, date, notes}
```

## Commands (local, from `~/Desktop/Nexus-main`)
```
.venv/bin/python -B data/evaluation/reviewed_v1/validate_annotations.py   # integrity + validation status
```
`build_annotations.py` has already been run. It refuses to overwrite its outputs, so a rebuild means a new version directory.

## Not done here (by design)
No production code, PRISM checkpoint or tokenizer, STAIR lexicon, frequency file or fusion weights were changed. Nothing was trained.
No held-out test or team gold data was read. Nothing was committed. A reviewed scorer will be added only after the review.

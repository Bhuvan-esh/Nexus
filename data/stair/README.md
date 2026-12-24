# STAIR data

Both files are derived from the PRISM corpus **train** split
(`../PRISM/data/processed_v2/train.txt`) and are rebuilt by
`python eval/build_transliteration_sets.py`.

| File | Content |
|---|---|
| `attested_lexicon.json` | English words with the Kannada spellings that appear next to them as `<Kannada> (<English>)` glosses, with counts. Human-written, not individually verified (estimated pair precision about 93% on a reviewed sample of the test split). |
| `kannada_word_frequencies.tsv.gz` | Kannada word types with frequency ≥ 3 (737,919 types), tab-separated `word<TAB>count`. |

## Sources and attribution

The underlying text comes from:

* **Kannada Wikipedia** (dump of 2023-11-01, via the `wikimedia/wikipedia`
  dataset). Text licensed under CC BY-SA 3.0 and the GFDL; © Wikipedia
  contributors. Share-alike applies to redistributed derivatives of the text.
* **Sangraha** (AI4Bharat), *verified* Kannada split, shard 0. Licensed
  CC-BY-4.0. Khan, M. S. U. R. et al. (2024), *IndicLLMSuite: A Blueprint for
  Creating Pre-training and Fine-Tuning Datasets for Indian Languages*.

The files contain word lists and counts, not running text, but they are
derived from the sources above. Keep this attribution with any copy, and
review the share-alike requirement before publishing them.

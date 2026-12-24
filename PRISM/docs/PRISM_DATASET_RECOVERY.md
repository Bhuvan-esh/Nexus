# PRISM Dataset Recovery Report

## Audit scope

This report follows `docs/PRISM_INITIAL_AUDIT.md` and inspects:

- The local PRISM data and `src/prism/data.py`.
- The NEXUS Git repository and its Git LFS pointer files.
- Local and system Git LFS object stores.
- The Aksharantar archive and extracted JSON files.
- Local IndicCorp, CulturaX, and Alar metadata and derived artifacts.

No data was downloaded and no training was started.

## Git LFS recovery findings

Both NEXUS files are 134-byte pointer documents rather than Parquet payloads:

| Original path | SHA-256 object | Declared payload size |
|---|---|---:|
| `data/corpus/indiccorp/kan_Knda_0000.parquet` | `1881f31005eb732e8ca7a4fbde0095088a8bd8a5431ade9efed73c829854ee37` | 215,774,754 bytes (205.76 MiB) |
| `data/corpus/train-00000.parquet` | `ea9990ac527635e38820ab91f9d23a7e1ce0d5fbf8d0b42d5fb7de3ad8767` | 197,600,291 bytes (188.41 MiB) |

The exact object paths were checked under local Git LFS object stores. Neither OID was present. Git LFS is not installed (`git lfs` is unavailable), and no payload object was found elsewhere in the searched local caches.

Total declared download size: **413,375,045 bytes (394.17 MiB)**, excluding Git or compression overhead.

## Local dataset inventory

| Dataset | Language/script | Source | Licence | Approximate size | Format | MLM suitability | Download |
|---|---|---|---|---:|---|---|---|
| PRISM synthetic smoke text | Kannada/Kannada | Generated `train.txt` | N/A | 500 lines, 92,390 bytes | Text | Unsuitable: repetitive synthetic text | Already local |
| Aksharantar Kannada | Kannada word pairs plus Romanized English | Dakshina, Wikidata, Samanantar, IndicCorp, AK-Freq/AK-NEF/AK-NEI | No licence file in local archive; mixed provenance | 490,013,513 bytes extracted/83,634,360-byte zip | JSONL | Low: supervised transliteration pairs are words, not natural sentence context | Already local |
| IndicCorp Kannada metadata | Kannada | AI4Bharat/IndicCorpV2 | Metadata declares CC0 | 2,482,191 sentences / 22,171,746 tokens reported | Metadata plus pointer-derived missing payload | High if payload is retrieved | External 215,774,754 bytes declared for one local pointer |
| NEXUS training parquet | Unknown until payload audit | Unverified local pointer | Unknown | 197,600,291 bytes declared | Pointer, intended Parquet | Unknown; licence/source must be confirmed | External 197,600,291 bytes |
| CulturaX Kannada aggregate | Kannada | Indic-LLM-Labs/CulturaX-Kn | Dataset licence not locally recorded | 21,220,996 tokens / 528,381 unique words in aggregate metadata | Frequency JSON and vocabulary text | Low directly: no natural sentence records are present locally | Local aggregation only; source payload/licence not available |
| Alar dictionary | Kannada words and English definitions | Alar project by V. Krishna | ODC-ODbL | 156,672 entries / 139,408 valid Kannada words | YAML, vocabulary text | Low: dictionary entries lack natural sentence context | Already local |
| Kannada Wikipedia | Kannada natural text | Wikimedia/Wikipedia | CC BY-SA requires source/attribution and share-alike review | Dump size not measured; payload unavailable locally | XML dump | High with confirmed licence/export | External; exact size must be measured before approval |

### Candidate natural-text corpora

The main recommended source is **AI4Bharat IndicCorpV2 Kannada** because the local metadata reports 2.48 million sentences, 22.17 million tokens, and CC0 licensing. The corpus should still be downloaded, re-audited for text-column correctness, Unicode, Romanized contamination, boilerplate, and source composition.

Other viable sources require separate licence verification:

- **CulturaX Kannada**: suitable if the underlying natural-text records are retrievable and its dataset licence is verified. Current local files are only frequency/vocabulary aggregates.
- **OSCAR 23.10 Kannada**: potentially suitable, but the licence/source lineage must be verified at release level and the exact download size measured.
- **CC-100 Kannada**: potentially suitable, but local availability and licence/redistribution terms must be confirmed before use.
- **Kannada Wikipedia**: natural text with clear editorial provenance and CC BY-SA, but suitable use requires attribution and share-alike obligations.

No external web download was performed, so corpora other than the local NEXUS pointers have no fabricated size estimate.

## Aksharantar findings

The archive is 87.63 MiB compressed and 490.01 MiB across three extracted JSON files:

| Split | Records | Unique Kannada native words | SHA-256 |
|---|---:|---:|---|
| Train | 2,906,728 | 2,871,160 | `64fd9eee186cc310d43776c1d549e0a6d4bdaaf438ba66bc80b9914558228c85` |
| Validation | 7,025 | 4,498 | `09d1e8e9c76768d2b98cb961db136957a1de211d7878878802081f13087bbef8` |
| Test | 11,380 | 6,592 | `37f4a0c2615e54f0374993faf7f27209e95e3c7bef4f846ad10dd43bb12cfe6c` |

Every native value inspected contains Kannada-script characters, but the records are transliteration pairs such as a Kannada native word and its Romanized English form. They are useful for supervised NEXUS/AKSHARANTAR work, not as ordinary MLM sentence sequences.

The archive contains no local licence file. It mixes Dakshina, Wikidata, Samanantar, IndicCorp and Aksharantar-specific sources. Its licence and redistribution status must not be assumed. It should not be used for PRISM pretraining until source-level licences are confirmed.

## Local evidence not suitable as a full corpus

- `data/processed/train.txt`: 500 repeated AI-generated/synthetic sample lines; preserve but exclude.
- `datasets/aksharantar/extracted/*.json`: word-pair data; exclude from MLM pretraining.
- `data 1/culturax_kn_vocab.txt` and `culturax_kn_frequencies.json`: aggregate statistics only; no sentence context.
- `data 1/kn_IN.dic` and `alar.yml`: dictionary and translation data; unsuitable as primary natural-text pretraining.

No sufficient real-sentence corpus is currently available locally.

## Reproducible preparation pipeline

Near-duplicate removal is documented as not implemented. The current pipeline
removes exact normalized document digests only. Before real-corpus training,
run a reproducible MinHash or 5-word-shingle overlap check and record rejected
and split-overlap counts. This is a data-integrity gate, not an optional
cosmetic cleanup.

The existing `prepare_parquet()` implementation provides NFC normalization, exact cross-document deduplication and deterministic document hashing. It needs to be extended rather than replacing it:

1. Validate UTF-8 and NFC-normalize all text.
2. Reject empty records, HTML-only records, control-character-heavy records, truncated records and non-Kannada records.
3. Preserve ZWJ/ZWNJ only when internally valid; filter known corruption patterns.
4. Segment documents into sentences only when a reliable sentence boundary exists. Do not split word-pair data.
5. Remove exact duplicates across all sources.
6. Add optional near-duplicate detection using token n-gram MinHash or an equivalent reproducible index. Because this can be computationally expensive, it should be reported separately from exact deduplication.
7. Split by document, not sentence, with seed `13`, then 90/5/5 train/validation/test.
8. Check cross-split exact and near-duplicate overlap; stop on leakage.
9. Train the SentencePiece tokenizer only on the training split.
10. Write source manifests, normalized record counts, rejected-record counts, split checksums and exact/near-duplicate statistics.

Existing CLI commands:

```bash
prism audit \
  /path/to/kan_Knda.parquet \
  --output data/audit.json

prism prepare \
  /path/to/kan_Knda.parquet \
  --output-dir data/processed \
  --train-percent 90 \
  --validation-percent 5 \
  --seed 13
```

Recommended manifest shape:

```json
{
  "schema": "prism-corpus-v1",
  "seed": 13,
  "source": [],
  "license": [],
  "sha256": {},
  "normalization": "NFC",
  "split_by": "document_sha256",
  "near_duplicate_method": null,
  "counts": {
    "train_documents": 0,
    "validation_documents": 0,
    "test_documents": 0,
    "train_tokens": 0,
    "validation_tokens": 0,
    "test_tokens": 0
  }
}
```

## Recommended corpus

**Recommended:** AI4Bharat IndicCorpV2 Kannada, provided that the `CC0` declaration is confirmed and the payload is successfully audited.

Justification:

- It is a natural-text corpus rather than a transliteration-pair corpus.
- Local metadata reports 2.48 million Kannada sentences and 22.17 million Kannada tokens.
- The local metadata declares CC0.
- It is still roughly only 22 million tokens, so PRISM-S is much more appropriate than PRISM-M until additional verified text raises the total above 100 million clean tokens.

The full NEXUS two-parquet set may be supplementary, but both payload licences and provenance must be verified before use. The second pointer's source is not locally auditable.

## Training-readiness checklist

- [ ] Real Kannada natural-text payload retrieved.
- [ ] Source licence and attribution independently verified.
- [ ] Text column and record format audited.
- [ ] Kannada-script and mixed-script policy applied.
- [ ] Corrupt/empty/HTML/boilerplate records rejected.
- [ ] Exact duplicates removed across sources.
- [ ] Near-duplicate method selected and overlap measured.
- [ ] Document-level 90/5/5 split created.
- [ ] Train/validation/test overlap independently checked.
- [ ] Tokenizer trained on training split only.
- [ ] Dataset manifest and SHA-256 checksums recorded.
- [ ] More than 100 million clean training tokens only if PRISM-M is considered.
- [ ] Existing smoke corpus and checkpoints preserved.
- [ ] Smoke test passes on the real corpus preparation pipeline.

## Final determination

**Sufficient data is not available locally.**

External acquisition is required. The immediate approval request should cover retrieving the two known NEXUS LFS pointers, for 215,774,754 and 197,600,291 bytes respectively, only after licence/source confirmation. The recommended first acquisition is the IndicCorpV2 Kannada payload identified in local metadata, with an exact transfer size still to be confirmed from the official artifact metadata before download.

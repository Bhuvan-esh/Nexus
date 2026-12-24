# NEXUS basic English-to-Kannada transliteration prototype

This terminal prototype uses only Python's standard library. It transliterates
pronunciation approximately; it does not translate meaning and does not use a
pretrained model.

## Run

From the project directory, run:

```powershell
python .\nexus\main.py
```

Enter one sentence when prompted. The program prints the result of each
pipeline stage.

## Modules

- `main.py` connects the nine stages and provides the terminal input.
- `validation.py` rejects empty input and characters outside ASCII Latin,
  digits, whitespace, and the listed common punctuation.
- `normalization.py` lowercases text, collapses whitespace, and cleans spaces
  around sentence punctuation and brackets.
- `tokenizer.py` separates words, numbers, and punctuation while retaining
  whether a space preceded each token.
- `pronunciation.py` reports configured English spelling patterns. These are
  heuristics and are not a complete pronunciation dictionary.
- `candidate_generation.py` loads JSON dictionary entries and produces a
  second candidate using consonant, vowel, and common letter-combination rules.
- `candidate_ranking.py` scores dictionary matches at +100, rule candidates at
  +45, each detected pattern at +2, and Kannada-script-only candidates at +5.
  A Latin fallback gets -25. Highest score wins, so dictionary evidence takes
  priority; unknown words use the approximate spelling-rule candidate.
- `postprocessing.py` reconstructs the token sequence and applies Unicode NFC.
- `transliteration_dictionary.json` contains the small hand-authored vocabulary.

## Known limitations

English spelling does not uniquely determine pronunciation. The rule candidate
is therefore approximate, especially for accents, names, irregular words,
silent letters, and consonant clusters. Dictionary entries only cover the
small vocabulary in the JSON file. Unknown words are rule-transliterated and
may be inaccurate; the pipeline prints their candidate source so this is
visible. If the rule engine ever cannot produce a candidate, it preserves that
token in Latin script instead of silently dropping it. Unsupported Unicode
characters are rejected rather than guessed. Numbers and punctuation pass
through unchanged.

# Mixed-language and text-preservation validation

**Contract (v1.0):** the output equals the input with only the Latin-script word spans
replaced by their Kannada transliterations. The only addition is a ZWNJ where a
transliteration touches a Kannada word across a virama. Every other code point is preserved
byte for byte.

## Real-model results (PRISM step 9000)

| Suite | Result |
|---|---|
| v0 12-case suite, v0 expectations (`mixed_language/v0_12_cases_real_prism.json`) | **11/12**. The one failure, `repeated_spaces_and_newlines`, expected the old collapsed whitespace. v1.0 now preserves it exactly (`'  ನಮಸ್ಕಾರ   ರವಿ \n\n ಹೇಗಿದ್ದೀರಿ  '`), which is the intended Implementation 8 change. |
| Same 12 cases, v1 contract (`v1_12_cases_real_prism.json`, `run_cases_v1.py`) | **12/12** |
| `test_mixed_language.py` + `test_text_preservation.py` + `test_candidate_generation.py` with `PRISM_ENABLED=1` | **45 passed, 19 subtests** (`real_prism_suites_junit.xml`) |
| Dev set through the public API | 394 sentences routed `mixed`, 1 `kn-Latn`; 395/395 sentence invariants hold; top-1 76.46% |

## Edge-case coverage (`tests/test_text_preservation.py`, also in the fake-PRISM suite)

| Category | Example | Checked |
|---|---|---|
| Kannada sentence with English name | `ನಿನ್ನೆ Rahul ಬೆಂಗಳೂರಿಗೆ ಬಂದ.` | name transliterated, rest byte-identical |
| English words with Kannada suffixes | `Googleನಲ್ಲಿ Rahulನ Facebookಗೆ` | each word transliterated; ZWNJ before a suffix after a virama |
| Multiple English words | `ನಾನು laptop, mobile ಮತ್ತು tablet ಖರೀದಿಸಿದೆ` | all 3, in order |
| Technical terminology | `photosynthesis ಮತ್ತು chlorophyll` | ✅ |
| Acronyms | `ISRO, NASA ಮತ್ತು DNA` | letter readings (ಡಿಎನ್ಎ) |
| URLs and e-mails | `https://example.com/path?q=1`, `me@example.org` | untouched |
| Numbers | `2024ರಲ್ಲಿ 3.5 kg … 1,200` | untouched |
| Kannada / Indic punctuation | `।`, `॥` | untouched |
| English punctuation | `( ) : " ! — ?` | untouched |
| Repeated spaces | 5 spaces / 3 spaces | identical whitespace runs |
| Newlines, tabs, CRLF | `\t`, `\r\n`, `\n\n\n`, trailing `\n` | identical |
| Leading/trailing whitespace | `"   … "` | kept |
| NBSP / thin space | ` `, ` ` | kept |
| Decomposed Kannada | `ಕೊ…` | **not** re-normalized |
| Joiners inside Kannada | ZWJ/ZWNJ | kept |
| Emoji and symbols | `😀 ₹500 @user #tag` | kept |
| Romanized Kannada | `namaskara neevu hegiddira` | transliterated |
| Kannada-English-Kannada sequence | `ನಾನು Python ಕಲಿತೆ … Java … C ಇಷ್ಟ` | order preserved |
| Curly apostrophe word | `Rahul’s` | engines receive `Rahul's`; output keeps the user's `’` source |
| Virama-final Kannada before a word | `ಸ್Rahul` | ZWNJ prevents a conjunct (new reverse rule) |
| Pure Kannada | any whitespace/punctuation | returned exactly |

`normalized_text` is still reported, collapsed as before, for clients that use it;
`input_text` is the raw text.

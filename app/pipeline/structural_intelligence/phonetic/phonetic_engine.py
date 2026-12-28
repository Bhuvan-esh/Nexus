"""Engine 1 -- phonetic candidate generation (English word -> Kannada spellings).

Two pronunciation hypotheses are generated for every Latin-script word:

* **English reading** -- CMU Pronouncing Dictionary, then the g2p-en neural
  G2P model, then approximate letter-to-sound rules (``src.pronunciation``),
  mapped phoneme-by-phoneme to Kannada with documented convention variants
  (``src.phoneme_mapping``). Alternative CMUdict pronunciations (e.g. the two
  readings of "read") are kept as separate candidates.
* **Indian-romanization reading** -- the word read as a romanized Indian word
  or personal name (``indic_romanization``).
* **Spelling-informed English reading** -- the English pronunciation with
  reduced vowels restored to the written vowel, as Kannada loanword spelling
  does (Bipolar -> ಬೈಪೋಲಾರ್, medicine -> ಮೆಡಿಸಿನ್; ``spelling_reading``).

The reliability of each reading depends on the evidence: a CMUdict hit means
the word is a known English word, so the English reading is trusted more; a
word missing from CMUdict is often an Indian name, so the romanized reading is
trusted more. These priors are configuration, tuned on validation data.

The curated lexicon of ``src.candidate_generator`` is *not* used here: verified
spellings are retrieval evidence and belong to STAIR (Engine 3). This keeps the
contribution of each engine measurable.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from app.pipeline.structural_intelligence.phonetic.indic_romanization import romanized_candidates
from app.pipeline.structural_intelligence.phonetic.spelling_reading import spelling_readings
from src.candidate_generator import SOURCE_RELIABILITY, _p2k_candidates
from src.phoneme_mapping import P2KOptions, phonemes_to_kannada
from src.pronunciation import pronounce

WORD = re.compile(r"^[A-Za-z][A-Za-z'\-]*$")

# Conventional Kannada spellings of English letter names, for acronyms.
LETTER_NAMES = {
    "A": "ಎ", "B": "ಬಿ", "C": "ಸಿ", "D": "ಡಿ", "E": "ಇ", "F": "ಎಫ್", "G": "ಜಿ", "H": "ಎಚ್",
    "I": "ಐ", "J": "ಜೆ", "K": "ಕೆ", "L": "ಎಲ್", "M": "ಎಂ", "N": "ಎನ್", "O": "ಒ", "P": "ಪಿ",
    "Q": "ಕ್ಯೂ", "R": "ಆರ್", "S": "ಎಸ್", "T": "ಟಿ", "U": "ಯು", "V": "ವಿ", "W": "ಡಬ್ಲ್ಯು",
    "X": "ಎಕ್ಸ್", "Y": "ವೈ", "Z": "ಝಡ್",
}


def acronym_spelling(word: str) -> str | None:
    """Letter-by-letter reading of an all-capitals token (DNA -> ಡಿಎನ್ಎ)."""
    if 2 <= len(word) <= 6 and word.isalpha() and word.isupper():
        return "".join(LETTER_NAMES[ch] for ch in word)
    return None


@dataclass(frozen=True)
class PhoneticConfig:
    english_prior_cmudict: float = 1.0
    english_prior_g2p: float = 0.75
    english_prior_rules: float = 0.5
    indic_prior_known_english: float = 0.45
    indic_prior_unknown: float = 0.9
    acronym_score: float = 1.0
    max_candidates: int = 12
    max_indic_candidates: int = 8
    # Spelling-informed English reading (score factor relative to the G2P reading).
    spelling_factor: float = 0.93
    spelling_o_factor: float = 0.9
    spelling_final_factor: float = 0.93
    spelling_enabled: bool = True


@dataclass
class PhoneticCandidate:
    text: str
    score: float
    sources: list[str]
    details: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"text": self.text, "score": round(self.score, 4), "sources": self.sources, "details": self.details}


@dataclass
class PhoneticAnalysis:
    word: str
    pronunciation_source: str
    phonemes: list[str]
    alternatives: list[list[str]]
    known_english_word: bool
    candidates: list[PhoneticCandidate]
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "word": self.word,
            "pronunciation_source": self.pronunciation_source,
            "phonemes": self.phonemes,
            "alternative_pronunciations": self.alternatives,
            "known_english_word": self.known_english_word,
            "candidates": [c.as_dict() for c in self.candidates],
            "note": self.note,
        }


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


class PhoneticEngine:
    def __init__(self, config: PhoneticConfig | None = None) -> None:
        self.config = config or PhoneticConfig()

    def analyze(self, word: str) -> PhoneticAnalysis:
        return _analyze_cached(word, self.config)


@lru_cache(maxsize=50_000)
def _analyze_cached(word: str, config: PhoneticConfig) -> PhoneticAnalysis:
    if not word or not WORD.match(word):
        return PhoneticAnalysis(word, "none", [], [], False, [], note="not a Latin-script word")
    pronunciation = pronounce(word)
    known = pronunciation.source == "cmudict"
    english_prior = {
        "cmudict": config.english_prior_cmudict,
        "g2p-en": config.english_prior_g2p,
    }.get(pronunciation.source, config.english_prior_rules)
    merged: dict[str, PhoneticCandidate] = {}

    def add(text: str, score: float, source: str, detail: dict[str, Any]) -> None:
        text = _nfc(text)
        if not text:
            return
        existing = merged.get(text)
        if existing is None:
            merged[text] = PhoneticCandidate(text, score, [source], [detail])
            return
        existing.score = max(existing.score, score)
        if source not in existing.sources:
            existing.sources.append(source)
        existing.details.append(detail)

    for candidate in _p2k_candidates(pronunciation):
        source = f"english_g2p:{pronunciation.source}"
        add(
            candidate["kannada"],
            float(candidate["phonetic_score"]) * english_prior,
            source,
            {"reading": "english", "variant": candidate["variant"], "coverage": candidate["coverage"]},
        )
    if config.spelling_enabled and pronunciation.phonemes:
        reliability = SOURCE_RELIABILITY.get(pronunciation.source, 0.5)
        for label, phonemes in spelling_readings(word, tuple(pronunciation.phonemes)):
            factor = {"spelling": config.spelling_factor, "spelling_o": config.spelling_o_factor,
                      "spelling_final": config.spelling_final_factor}[label]
            options = [("primary", P2KOptions(), 1.0)]
            if any(p[:-1] in ("IY", "UW") and p[-1:] in "12" for p in phonemes):
                options.append(("tense_vowel_short", P2KOptions(tense_vowel_length="short"), 0.95))
            for variant, p2k_options, variant_factor in options:
                result = phonemes_to_kannada(phonemes, p2k_options)
                if result.text:
                    add(
                        result.text,
                        result.coverage * reliability * factor * variant_factor * english_prior,
                        f"english_spelling:{pronunciation.source}",
                        {"reading": label, "variant": variant, "coverage": result.coverage},
                    )
    spelled = acronym_spelling(word)
    if spelled:
        # All-capitals tokens are usually read letter by letter; word readings stay as alternatives.
        add(spelled, config.acronym_score, "acronym_letters", {"reading": "letters"})
    indic_prior = config.indic_prior_known_english if known else config.indic_prior_unknown
    for text, score in romanized_candidates(word.replace("'", "").replace("-", ""), config.max_indic_candidates):
        add(text, score * indic_prior, "indic_romanization", {"reading": "indic", "variant_score": score})

    ranked = sorted(merged.values(), key=lambda c: (-c.score, c.text))[: config.max_candidates]
    return PhoneticAnalysis(
        word=word,
        pronunciation_source=pronunciation.source,
        phonemes=list(pronunciation.phonemes),
        alternatives=[list(a) for a in pronunciation.alternatives],
        known_english_word=known,
        candidates=ranked,
        note=pronunciation.note,
    )


phonetic_engine = PhoneticEngine()

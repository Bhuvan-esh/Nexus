"""Engine 3 -- STAIR retrieval of verified and attested Kannada spellings.

Evidence tiers (each result says which one it came from):

* ``verified`` -- curated by the NEXUS team: the STAIR Table-of-Contents
  entities (``toc_tree``), the curated lexicon in ``src.candidate_generator``,
  ``nexus/transliteration_dictionary.json`` and entries hot-registered by the
  adaptive-learning pipeline after its validation gates.
* ``attested`` -- spellings found as ``<Kannada> (<English>)`` glosses in the
  PRISM corpus *train* split (``data/stair/attested_lexicon.json``), with
  attestation counts. Human-written but not individually verified.
* ``exonym`` -- conventional Kannada names for colonial English place names
  (Bangalore -> ಬೆಂಗಳೂರು). The documented NEXUS policy is strict phonetic
  rendering (ಬ್ಯಾಂಗಲೋರ್), so these are offered as alternatives with lower
  confidence rather than as the primary answer.

Matching is exact on the lower-cased English word. When there is no exact
match, a fuzzy match on the consonant skeleton (``phonetic_key``) plus a small
letter edit distance returns lower-confidence results. The earlier prefix
matching ("ban" matched "bangalore") was removed: it produced unrelated
candidates for short inputs.
"""

from __future__ import annotations

import json
import logging
import math
import os
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.pipeline.structural_intelligence.retrieval.phonetic_key import _levenshtein, english_skeleton
from app.pipeline.structural_intelligence.retrieval.toc_tree import StructuredToCTree, ToCNode

logger = logging.getLogger("nexus.stair")
REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_ATTESTED_LEXICON = REPO_ROOT / "data" / "stair" / "attested_lexicon.json"
DEFAULT_DICTIONARY = REPO_ROOT / "nexus" / "transliteration_dictionary.json"
DEFAULT_WORD_FREQUENCIES = REPO_ROOT / "data" / "stair" / "kannada_word_frequencies.tsv.gz"

EXONYM_ALIASES = frozenset(
    {"bangalore", "mysore", "belgaum", "gulbarga", "shimoga", "mangalore", "bellary", "udipi", "dussehra"}
)
CONFIDENCE_EXACT_VERIFIED = 0.98
CONFIDENCE_EXONYM = 0.55
FUZZY_FACTOR = 0.6
ATTESTATION_SATURATION = 20
ATTESTED_CONFIDENCE_VERSION = "support-v2"
FUZZY_MIN_LENGTH = 6
FUZZY_MIN_ATTESTATIONS = 2


@dataclass
class RetrievedEntity:
    canonical_kannada: str
    category_path: str
    matched_alias: str
    confidence: float
    metadata: Dict[str, Any]
    tier: str = "verified"
    match: str = "exact"
    evidence_count: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kannada": self.canonical_kannada,
            "category_path": self.category_path,
            "matched_alias": self.matched_alias,
            "confidence": round(self.confidence, 4),
            "tier": self.tier,
            "match": self.match,
            "evidence_count": self.evidence_count,
        }


@dataclass
class _Entry:
    kannada: str
    tier: str
    confidence: float
    category_path: str
    alias: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    evidence_count: int = 0


def _lexicon_key(english: str) -> str:
    """Acronyms (all capitals, up to 6 letters) keep their case so that, e.g.,
    the acronym AT (ಎಟಿ) does not answer the English word "at"."""
    return english if english.isupper() and english.isalpha() and len(english) <= 6 else english.lower()


def _nfc(text: str) -> str:
    # Joiners (ZWJ/ZWNJ) do not change a Kannada spelling; drop them so variants merge.
    return unicodedata.normalize("NFC", text).replace("\u200c", "").replace("\u200d", "").strip()


class STAIRRetriever:
    """Structured retrieval over verified entities and attested spellings."""

    def __init__(
        self,
        toc_tree: Optional[StructuredToCTree] = None,
        attested_lexicon_path: Optional[Path] = None,
        load_attested: bool = True,
    ):
        self.toc = toc_tree or StructuredToCTree()
        self.inverted_index: Dict[str, List[ToCNode]] = {}
        self._entries: Dict[str, List[_Entry]] = {}
        self._skeleton_index: Dict[str, List[str]] = {}
        path = attested_lexicon_path or Path(os.getenv("STAIR_ATTESTED_LEXICON", DEFAULT_ATTESTED_LEXICON))
        self.attested_source: Optional[str] = None
        self.frequency_source: Optional[str] = None
        self._frequencies: Optional[Dict[str, int]] = None
        self._frequency_path = Path(os.getenv("STAIR_WORD_FREQUENCIES", DEFAULT_WORD_FREQUENCIES))
        # stats() walks every entry; it is reported on every request, so cache it
        # and invalidate whenever an entry is added (profiling: ~7 ms/request).
        self._stats_cache: Optional[Dict[str, Any]] = None
        self._build_index()
        self._load_curated()
        if load_attested:
            self._load_attested(Path(path))

    # ------------------------------------------------------------------
    # Index construction
    # ------------------------------------------------------------------

    def _build_index(self) -> None:
        self.inverted_index.clear()
        self._index_node(self.toc.root)

    def _index_node(self, node: ToCNode) -> None:
        if node.canonical_kannada:
            self._add_to_index(node.canonical_kannada.lower(), node)
            for alias in node.aliases:
                self._add_to_index(alias.lower(), node)
                self._add_entry(
                    alias.lower(),
                    _Entry(
                        kannada=_nfc(node.canonical_kannada),
                        tier="exonym" if alias.lower() in EXONYM_ALIASES else "verified",
                        confidence=CONFIDENCE_EXONYM if alias.lower() in EXONYM_ALIASES else CONFIDENCE_EXACT_VERIFIED,
                        category_path=node.path,
                        alias=alias.lower(),
                        metadata=dict(node.metadata),
                    ),
                )
        for child in node.children.values():
            self._index_node(child)

    def _add_to_index(self, key: str, node: ToCNode) -> None:
        nodes = self.inverted_index.setdefault(key, [])
        if node not in nodes:
            nodes.append(node)

    def _add_entry(self, key: str, entry: _Entry) -> None:
        self._stats_cache = None
        key = _lexicon_key(key.strip())
        if not key:
            return
        entries = self._entries.setdefault(key, [])
        for existing in entries:
            if existing.kannada == entry.kannada:
                # Keep the stronger evidence, accumulate attestations. An exonym
                # stays an exonym: corpus frequency does not override the
                # strict-phonetic policy for colonial place names.
                if existing.tier != "exonym" and entry.confidence > existing.confidence:
                    existing.tier, existing.confidence = entry.tier, entry.confidence
                    existing.category_path = entry.category_path
                existing.evidence_count += entry.evidence_count
                return
        entries.append(entry)
        if " " not in key:
            skeleton = english_skeleton(key)
            if skeleton:
                bucket = self._skeleton_index.setdefault(skeleton, [])
                if key not in bucket:
                    bucket.append(key)

    def _load_curated(self) -> None:
        try:
            from src.candidate_generator import CURATED_LEXICON
        except Exception:  # pragma: no cover - src is part of the repository
            CURATED_LEXICON = {}
        for english, spellings in CURATED_LEXICON.items():
            for spelling in spellings:
                canonical = bool(spelling.get("is_canonical"))
                self._add_entry(
                    english,
                    _Entry(_nfc(spelling["kannada"]), "verified", 0.95 if canonical else 0.75,
                           "lexicon/curated", english, {"canonical": canonical}),
                )
        if DEFAULT_DICTIONARY.is_file():
            try:
                data = json.loads(DEFAULT_DICTIONARY.read_text(encoding="utf-8"))
                for english, kannada in data.items():
                    if isinstance(kannada, str):
                        self._add_entry(english, _Entry(_nfc(kannada), "verified", 0.95, "lexicon/nexus_dictionary", english))
            except (OSError, ValueError) as error:
                logger.warning("Could not read %s: %s", DEFAULT_DICTIONARY, error)

    def _load_attested(self, path: Path) -> None:
        if not path.is_file():
            logger.warning("STAIR attested lexicon not found at %s; only verified entries are available", path)
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            logger.warning("Could not read attested lexicon %s: %s", path, error)
            return
        self.attested_source = str(path)
        for english, entry in data.get("entries", {}).items():
            total = max(1, int(entry.get("total", 1)))
            for kannada, count in entry.get("spellings", {}).items():
                share = int(count) / total
                # Evidence grows with the number of attestations (saturating at
                # about 20) and with the spelling's share of them: a spelling
                # seen once is weak evidence (0.56 at share 1.0), one seen 20+
                # times as the dominant spelling is strong (up to 0.95).
                support = min(1.0, math.log1p(int(count)) / math.log1p(ATTESTATION_SATURATION))
                confidence = min(0.95, 0.45 + 0.5 * share * support)
                self._add_entry(
                    english,
                    _Entry(_nfc(kannada), "attested", round(confidence, 4), "lexicon/attested_corpus",
                           english, {"share": round(share, 4)}, evidence_count=int(count)),
                )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def register_verified_node(self, category_path: str, canonical_kannada: str, aliases: List[str], metadata: Dict[str, Any] = None):
        """Hot-update the ToC and the retrieval index without a restart."""
        node = self.toc.insert(category_path, canonical_kannada, aliases, metadata)
        if node.canonical_kannada:
            self._add_to_index(node.canonical_kannada.lower(), node)
        for alias in node.aliases:
            self._add_to_index(alias.lower(), node)
            self._add_entry(
                alias.lower(),
                _Entry(_nfc(node.canonical_kannada), "verified", CONFIDENCE_EXACT_VERIFIED, node.path,
                       alias.lower(), dict(node.metadata)),
            )
        return node

    def retrieve(self, query: str, fuzzy: bool = True, limit: int = 5) -> List[RetrievedEntity]:
        """Retrieve spellings for an English (Latin-script) word or phrase.

        Results are sorted by confidence. Exact verified matches have
        confidence 0.98; attested spellings 0.55-0.95 depending on support;
        fuzzy matches are scaled by ``FUZZY_FACTOR``.
        """
        if not query or not isinstance(query, str):
            return []
        raw = query.strip()
        key = raw.lower()
        results = []
        if _lexicon_key(raw) != key:  # acronym query: case-sensitive entries first
            results = [self._to_result(entry, raw, "exact") for entry in self._entries.get(raw, [])]
        results += [self._to_result(entry, key, "exact") for entry in self._entries.get(key, [])]
        # Fuzzy matching (misspellings such as "computr") only for longer words
        # and only from verified or repeatedly attested entries: short words
        # have tiny skeletons, and a single noisy attestation of a near-spelling
        # ("thin" ~ "thun") must not outweigh the phonetic engine.
        if not results and fuzzy and len(key) >= FUZZY_MIN_LENGTH and " " not in key:
            skeleton = english_skeleton(key)
            for other in self._skeleton_index.get(skeleton, []):
                if other == key or abs(len(other) - len(key)) > 2:
                    continue
                if _levenshtein(other, key) <= max(1, len(key) // 4):
                    for entry in self._entries[other]:
                        if entry.tier == "attested" and entry.evidence_count < FUZZY_MIN_ATTESTATIONS:
                            continue
                        result = self._to_result(entry, other, "phonetic_key")
                        result.confidence = round(result.confidence * FUZZY_FACTOR, 4)
                        results.append(result)
        merged: Dict[str, RetrievedEntity] = {}
        for result in results:
            current = merged.get(result.canonical_kannada)
            if current is None or result.confidence > current.confidence:
                merged[result.canonical_kannada] = result
        ordered = sorted(merged.values(), key=lambda r: (-r.confidence, -r.evidence_count, r.canonical_kannada))
        return ordered[:limit]

    def lookup_kannada(self, kannada: str) -> List[RetrievedEntity]:
        """Return entries whose canonical spelling equals ``kannada`` (used for already-Kannada input)."""
        text = _nfc(kannada)
        return [
            self._to_result(entry, key, "kannada")
            for key, entries in self._entries.items()
            for entry in entries
            if entry.kannada == text
        ]

    @staticmethod
    def _to_result(entry: _Entry, key: str, match: str) -> RetrievedEntity:
        return RetrievedEntity(
            canonical_kannada=entry.kannada,
            category_path=entry.category_path,
            matched_alias=key,
            confidence=entry.confidence,
            metadata=dict(entry.metadata),
            tier=entry.tier,
            match=match,
            evidence_count=entry.evidence_count,
        )

    # ------------------------------------------------------------------
    # Kannada lexical information: corpus word frequencies
    # ------------------------------------------------------------------

    def _load_frequencies(self) -> Dict[str, int]:
        if self._frequencies is not None:
            return self._frequencies
        frequencies: Dict[str, int] = {}
        if self._frequency_path.is_file():
            import gzip

            opener = gzip.open if self._frequency_path.suffix == ".gz" else open
            with opener(self._frequency_path, "rt", encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("#"):
                        continue
                    word, _, count = line.rstrip("\n").partition("\t")
                    if count:
                        frequencies[word] = int(count)
            self.frequency_source = str(self._frequency_path)
        else:
            logger.warning("Kannada word-frequency lexicon not found at %s", self._frequency_path)
        self._frequencies = frequencies
        return frequencies

    def word_frequency(self, kannada: str) -> int:
        """Corpus frequency of a Kannada spelling (0 if unseen); multi-word spellings use their rarest word."""
        frequencies = self._load_frequencies()
        words = _nfc(kannada).split()
        if not words:
            return 0
        return min(frequencies.get(word, 0) for word in words)

    def stats(self) -> Dict[str, Any]:
        if self._stats_cache is not None and self._frequencies is not None:
            return {**self._stats_cache, "entries_by_tier": dict(self._stats_cache["entries_by_tier"])}
        tiers: Dict[str, int] = {}
        for entries in self._entries.values():
            for entry in entries:
                tiers[entry.tier] = tiers.get(entry.tier, 0) + 1
        result = {
            "keys": len(self._entries),
            "entries_by_tier": tiers,
            "attested_source": self.attested_source,
            "attested_confidence": ATTESTED_CONFIDENCE_VERSION,
            "kannada_word_types": len(self._load_frequencies()),
        }
        self._stats_cache = result
        return {**result, "entries_by_tier": dict(tiers)}

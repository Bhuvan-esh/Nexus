"""Stage 4b: ARPAbet phoneme sequence -> Kannada script.

This module is deliberately separate from the G2P engine and from the API
layer.  It converts a phoneme sequence into Kannada aksharas using explicit,
documented conventions.  It does not translate meaning.

Conventions (see docs/PRONUNCIATION_CONVENTIONS.md):

* Consonant clusters use virama (್) between consonants; the final consonant
  before a vowel takes that vowel's matra.
* Word-final consonants take virama.
* English /æ/ (AE) is context-sensitive by default: a single onset consonant
  takes ya-phala (cat -> ಕ್ಯಾಟ್, happy -> ಹ್ಯಾಪಿ), a multi-consonant onset
  stays plain (class -> ಕ್ಲಾಸ್, stand -> ಸ್ಟಾಂಡ್), and a word-initial vowel
  uses the independent letter (apple -> ಆಪಲ್).  Explicit ``ya``/``plain``
  modes override this convention.
* English /ɔː/ (AO) is rendered as ಾ by default, but as ೋ before /r/
  (door -> ಡೋರ್, floor -> ಫ್ಲೋರ್); an optional ೊ variant is also available.
* English /ʃ/ (SH) is rendered with ಶ by default and ಷ in the -tion/-sion ending
  (both conventions measured on corpus-attested loanwords; earlier text: ಷ by default, common in English loanwords
  such as machine -> ಮಷೀನ್), with an optional ಶ variant.
* English /z/ (Z) is rendered with ಜ by default, with an optional ಸ variant for
  clusters such as trans-.
* Schwa /ʌ/ (AH) uses the inherent vowel by default, with an optional ೆ variant.
* ER is rendered as a following ರ್ (computer -> ಕಂಪ್ಯೂಟರ್, world -> ವರ್ಲ್ಡ್).
* NG becomes anusvara + ಗ before a vowel and ಂಗ್ word-finally; before another
  consonant it becomes anusvara (learning -> ಲರ್ನಿಂಗ್, sing -> ಸಿಂಗ್).
* A nasal immediately before a stop is optionally assimilated to anusvara
  (computer -> ಕಂಪ್ಯೂಟರ್, island -> ಐಲಂಡ್, strange -> ಸ್ಟ್ರೇಂಜ್).

Stress policy: CMUdict stress digits are preserved by the G2P stage.  In this
convention they are used only to choose short vs. long IY/UW (IY0 -> ಿ,
IY1/IY2 -> ೀ; UW0 -> ು, UW1/UW2 -> ೂ).  Stress is *not* treated as a general
predictor of Kannada vowel length, and it does not change AA, AO, ER, or the
lax vowels.  This is a documented convention, not a linguistic universal.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Sequence

from src.pronunciation import ARPABET_VOWELS, strip_stress

VIRAMA = "\u0ccd"  # ್
ANUSVARA = "\u0c82"  # ಂ

# ---------------------------------------------------------------------------
# Mapping tables
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VowelForm:
    """Independent form and matra (vowel sign) for one vowel."""

    independent: str
    matra: str | None  # None means the special ER rendering


_BASE_VOWELS: dict[str, VowelForm] = {
    "AA": VowelForm("ಆ", "ಾ"),
    "AE": VowelForm("ಆ", "ಾ"),
    "AH": VowelForm("ಅ", ""),
    "AO": VowelForm("ಆ", "ಾ"),
    "AW": VowelForm("ಔ", "ೌ"),
    "AY": VowelForm("ಐ", "ೈ"),
    "EH": VowelForm("ಎ", "ೆ"),
    "ER": VowelForm("ಎರ್", None),
    "EY": VowelForm("ಏ", "ೇ"),
    "IH": VowelForm("ಇ", "ಿ"),
    "IY": VowelForm("ಈ", "ೀ"),
    "OW": VowelForm("ಓ", "ೋ"),
    "OY": VowelForm("ಒಯ್", "ೊಯ್"),
    "UH": VowelForm("ಉ", "ು"),
    "UW": VowelForm("ಊ", "ೂ"),
}

_CONSONANTS: dict[str, str] = {
    "B": "ಬ",
    "CH": "ಚ",
    "D": "ಡ",
    "DH": "ದ",
    "DX": "ಡ",
    "F": "ಫ",
    "G": "ಗ",
    "HH": "ಹ",
    "JH": "ಜ",
    "K": "ಕ",
    "L": "ಲ",
    "M": "ಮ",
    "N": "ನ",
    "NG": "ಂಗ",  # normally expanded by _prepare_cluster; kept as a safe fallback
    "P": "ಪ",
    "R": "ರ",
    "S": "ಸ",
    "SH": "ಶ",
    "SSH": "ಷ",  # internal marker: SH in the -tion/-sion/-cian ending
    "T": "ಟ",
    "TH": "ಥ",
    "V": "ವ",
    "W": "ವ",
    "Y": "ಯ",
    "Z": "ಜ",
    "ZH": "ಝ",
}

_STOPS = frozenset({"P", "B", "T", "D", "K", "G", "CH", "JH"})
_NASALS = frozenset({"M", "N"})


# ---------------------------------------------------------------------------
# Options and result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class P2KOptions:
    """Explicit, inspectable conversion conventions.

    Every option changes a documented convention; none of them is a hidden
    word-specific substitution.
    """

    assimilate_nasals: bool = True
    tense_vowel_length: str = "stress"  # "stress", "long" or "short"
    # AE (/æ/) convention:
    #   "context" -> ್ಯಾ after a single consonant, ಾ after a cluster,
    #                independent ಆ word-initially
    #   "ya"      -> force ್ಯಾ after a consonant
    #   "plain"   -> force ಾ after a consonant
    ae_mode: str = "context"
    ae_as_ya: bool = False  # legacy alias; True forces "ya"
    ao_as_o: bool = False
    ah_as_e: bool = False
    oy_as_aay: bool = False
    sh_as_sha: bool = False  # legacy: force ಶ everywhere (now the default except -tion)
    sh_as_ssa: bool = False  # force ಷ everywhere
    z_as_s: bool = False
    final_ng_as_nga: bool = True

    def __post_init__(self) -> None:
        if self.tense_vowel_length not in {"stress", "long", "short"}:
            raise ValueError(
                "tense_vowel_length must be 'stress', 'long' or 'short'"
            )
        if self.ae_mode not in {"context", "ya", "plain"}:
            raise ValueError("ae_mode must be 'context', 'ya' or 'plain'")


DEFAULT_OPTIONS = P2KOptions()


@dataclass(frozen=True)
class P2KResult:
    """Kannada conversion output plus mapping diagnostics."""

    text: str
    options: P2KOptions
    mapped: int
    total: int
    unmapped: tuple[str, ...] = ()

    @property
    def coverage(self) -> float:
        """Fraction of input phonemes that had a Kannada mapping."""
        if self.total == 0:
            return 0.0
        return self.mapped / self.total

    @property
    def is_complete(self) -> bool:
        return self.total > 0 and not self.unmapped


# ---------------------------------------------------------------------------
# Vowel / consonant selection
# ---------------------------------------------------------------------------


def _vowel_form(
    base: str,
    stress: str,
    options: P2KOptions,
    onset_size: int = 0,
    next_base: str | None = None,
) -> VowelForm:
    """Return the Kannada form for a vowel under the chosen conventions.

    ``onset_size`` is the number of consonants immediately before the vowel.
    ``next_base`` is the following phoneme without stress, used by the
    context-sensitive AE and AO conventions.
    """
    if base == "ER":
        return _BASE_VOWELS["ER"]

    if base == "IY":
        if options.tense_vowel_length == "short" or (
            options.tense_vowel_length == "stress" and stress == "0"
        ):
            return VowelForm("ಇ", "ಿ")
        return _BASE_VOWELS["IY"]

    if base == "UW":
        if options.tense_vowel_length == "short" or (
            options.tense_vowel_length == "stress" and stress == "0"
        ):
            return VowelForm("ಉ", "ು")
        return _BASE_VOWELS["UW"]

    if base == "AE":
        # The default convention is context-sensitive rather than a flat
        # substitution.  A single onset consonant takes ya-phala (ಕ್ಯಾ), a
        # multi-consonant onset stays plain (ಸ್ಟಾ), and a word-initial vowel
        # uses the independent letter (ಆ).  The explicit modes override this.
        mode = "ya" if options.ae_as_ya else options.ae_mode
        if mode == "ya":
            return VowelForm("ಆ", "್ಯಾ")
        if mode == "plain":
            return VowelForm("ಆ", "ಾ")
        if onset_size == 1:
            return VowelForm("ಆ", "್ಯಾ")
        return VowelForm("ಆ", "ಾ")
    if base == "AO":
        if options.ao_as_o:
            return VowelForm("ಒ", "ೊ")
        # English /ɔːr/ is conventionally rendered ೋರ್ in Kannada loanwords
        # (door -> ಡೋರ್, floor -> ಫ್ಲೋರ್), while /ɔː/ elsewhere is ಾ
        # (ball -> ಬಾಲ್, thought -> ಥಾಟ್).
        if onset_size >= 1 and next_base == "R":
            return VowelForm("ಓ", "ೋ")
        return _BASE_VOWELS["AO"]
    if base == "EH" and next_base == "R":
        # /ɛər/ is conventionally long: chair -> ಚೇರ್, share -> ಶೇರ್, air -> ಏರ್.
        return VowelForm("ಏ", "ೇ")
    if base == "AH" and options.ah_as_e:
        return VowelForm("ಎ", "ೆ")
    if base == "OY" and options.oy_as_aay:
        return VowelForm("ಆಯ್", "ಾಯ್")

    return _BASE_VOWELS[base]


def _consonant_letter(base: str, options: P2KOptions) -> str:
    """Return the Kannada letter for a consonant under the chosen conventions."""
    if base in ("SH", "SSH") and options.sh_as_sha:
        return "ಶ"
    if base in ("SH", "SSH") and options.sh_as_ssa:
        return "ಷ"
    if base == "Z" and options.z_as_s:
        return "ಸ"
    return _CONSONANTS[base]


# ---------------------------------------------------------------------------
# Cluster rendering
# ---------------------------------------------------------------------------


def _prepare_cluster(
    cluster: Sequence[str], options: P2KOptions
) -> list[str]:
    """Apply NG and nasal+stop rules, returning consonants and ``"NASAL"``.

    ``"NASAL"`` is a marker for anusvara placed at the exact position where the
    nasal occurred, so clusters like [S, N, T] keep the correct order.
    """
    processed: list[str] = []
    index = 0
    while index < len(cluster):
        token = strip_stress(cluster[index])
        next_token = (
            strip_stress(cluster[index + 1]) if index + 1 < len(cluster) else None
        )

        if token == "NG":
            if next_token in _STOPS or (
                next_token is not None and next_token not in ARPABET_VOWELS
            ):
                # /ŋ/ before another consonant -> anusvara.
                processed.append("NASAL")
            else:
                # /ŋ/ before a vowel or word-finally -> anusvara + ಗ.
                processed.append("NASAL")
                processed.append("G")
            index += 1
            continue

        if (
            options.assimilate_nasals
            and token in _NASALS
            and next_token in _STOPS
        ):
            processed.append("NASAL")
            index += 1
            continue

        processed.append(token)
        index += 1

    return processed


def _render_cluster(
    cluster: Sequence[str],
    vowel: VowelForm | None,
    options: P2KOptions,
) -> list[str]:
    """Render one consonant cluster, optionally followed by a vowel."""
    if not cluster:
        return [vowel.independent] if vowel is not None else []

    processed = _prepare_cluster(cluster, options)

    if vowel is None:
        # Word-final NG is ಂಗ್ by default.  The optional convention can reduce
        # it to bare anusvara (ಸಿಂ instead of ಸಿಂಗ್).
        if (
            not options.final_ng_as_nga
            and len(processed) >= 2
            and processed[-2] == "NASAL"
            and processed[-1] == "G"
        ):
            processed = processed[:-1]
        # Word-final cluster: every consonant takes virama; NG was expanded to
        # anusvara + ಗ above, which naturally yields ಂಗ್.
        pieces: list[str] = []
        for item in processed:
            if item == "NASAL":
                pieces.append(ANUSVARA)
            else:
                pieces.append(_consonant_letter(item, options) + VIRAMA)
        return pieces

    # Find the last real consonant; it receives the vowel.
    consonant_positions = [
        position for position, item in enumerate(processed) if item != "NASAL"
    ]

    if not consonant_positions:
        # Only anusvara (or nothing) before the vowel.
        return [ANUSVARA] * len(processed) + [vowel.independent]

    last_consonant = consonant_positions[-1]
    pieces = []
    for position, item in enumerate(processed):
        if item == "NASAL":
            pieces.append(ANUSVARA)
        elif position == last_consonant:
            letter = _consonant_letter(item, options)
            if vowel.matra is None:
                # Special ER rendering: inherent consonant + ರ್.
                pieces.append(letter)
                pieces.append("ರ" + VIRAMA)
            else:
                pieces.append(letter + vowel.matra)
        else:
            pieces.append(_consonant_letter(item, options) + VIRAMA)
    return pieces


# ---------------------------------------------------------------------------
# Public conversion API
# ---------------------------------------------------------------------------


_BACK_VOWELS = frozenset({"UW", "UH", "OW", "AW"})


def phonemes_to_kannada(
    phonemes: Sequence[str],
    options: P2KOptions = DEFAULT_OPTIONS,
) -> P2KResult:
    """Convert an ARPAbet phoneme sequence to Kannada script.

    Unknown phonemes are skipped but reported in ``unmapped`` so callers can
    lower the candidate's coverage score instead of silently pretending the
    conversion was complete.
    """
    pieces: list[str] = []
    cluster: list[str] = []
    mapped = 0
    total = 0
    unmapped: list[str] = []

    # English /ʃ/: ಶ word-initially and word-finally (ship -> ಶಿಪ್, cash -> ಕ್ಯಾಶ್),
    # ಷ word-medially and in the -tion/-sion ending (machine -> ಮಷೀನ್,
    # information -> ಇನ್ಫರ್ಮೇಷನ್). Measured on corpus-attested loanwords:
    # initial 63:6 for ಶ, final 29:12 for ಶ, -tion 90:36 for ಷ, medial 42:52
    # (near tie; the team convention ಷ is kept). Both letters are offered as
    # variants, so PRISM and STAIR can still choose the other one.
    phonemes = [p for p in phonemes if p]
    for index, raw in enumerate(phonemes):
        if strip_stress(raw) == "SH" and 0 < index < len(phonemes) - 1:
            phonemes[index] = "SSH"
    previous_vowel: str | None = None
    for position, raw in enumerate(phonemes):
        if not raw:
            continue
        base = strip_stress(raw)
        total += 1

        if base in ARPABET_VOWELS:
            # Vowel hiatus (two vowels in a row inside a word): Kannada writes a
            # glide instead of a mid-word independent vowel -- ಯ after front
            # vowels, ವ after back/rounded vowels (Priya ಪ್ರಿಯ, not ಪ್ರೀಅ).
            glide = not cluster and previous_vowel is not None
            if glide:
                cluster = ["W"] if previous_vowel in _BACK_VOWELS else ["Y"]
            previous_vowel = base
            stress = raw[-1] if raw[-1].isdigit() else ""
            next_base = next(
                (
                    strip_stress(lookahead)
                    for lookahead in phonemes[position + 1 :]
                    if lookahead
                ),
                None,
            )
            pieces.extend(
                _render_cluster(
                    cluster,
                    _vowel_form(
                        base,
                        stress,
                        options,
                        # A glide is not a real onset (avoids ಯ್ಯಾ for AE).
                        onset_size=0 if glide else len(cluster),
                        next_base=next_base,
                    ),
                    options,
                )
            )
            cluster = []
            mapped += 1
        elif base in _CONSONANTS:
            cluster.append(base)
            previous_vowel = None
            mapped += 1
        else:
            unmapped.append(raw)

    if cluster:
        pieces.extend(_render_cluster(cluster, None, options))

    text = unicodedata.normalize("NFC", "".join(pieces))
    return P2KResult(
        text=text,
        options=options,
        mapped=mapped,
        total=total,
        unmapped=tuple(unmapped),
    )


def variants_for_phonemes(phonemes: Sequence[str]) -> list[tuple[str, P2KOptions]]:
    """Return a small, explainable set of convention variants for ranking.

    The primary conversion is always first.  Additional variants are only
    offered when the relevant phoneme is actually present; this avoids
    generating meaningless alternatives for every word.
    """
    bases = {strip_stress(phoneme) for phoneme in phonemes}
    variants: list[tuple[str, P2KOptions]] = [("primary", DEFAULT_OPTIONS)]

    if "AE" in bases:
        # The default is the context rule; expose both explicit overrides so
        # callers can see and compare the alternatives.
        variants.append(("ae_ya", P2KOptions(ae_mode="ya")))
        variants.append(("ae_plain", P2KOptions(ae_mode="plain")))
    if "AO" in bases:
        variants.append(("ao_as_o", P2KOptions(ao_as_o=True)))
    if "AH" in bases:
        variants.append(("ah_as_e", P2KOptions(ah_as_e=True)))
    if "OY" in bases:
        variants.append(("oy_as_aay", P2KOptions(oy_as_aay=True)))
    if "Z" in bases:
        variants.append(("z_as_s", P2KOptions(z_as_s=True)))
    if "SH" in bases:
        variants.append(("sh_as_ssa", P2KOptions(sh_as_ssa=True)))
        variants.append(("sh_as_sha", P2KOptions(sh_as_sha=True)))
    if any(
        strip_stress(phoneme) in _NASALS
        and index + 1 < len(phonemes)
        and strip_stress(phonemes[index + 1]) in _STOPS
        for index, phoneme in enumerate(phonemes)
    ):
        variants.append(
            ("no_nasal_assimilation", P2KOptions(assimilate_nasals=False))
        )
    if any(
        strip_stress(phoneme) in {"IY", "UW"}
        and phoneme[-1:] == "0"
        for phoneme in phonemes
    ):
        variants.append(
            ("tense_vowel_long", P2KOptions(tense_vowel_length="long"))
        )
    if any(
        strip_stress(phoneme) in {"IY", "UW"}
        and phoneme[-1:] in {"1", "2"}
        for phoneme in phonemes
    ):
        variants.append(
            ("tense_vowel_short", P2KOptions(tense_vowel_length="short"))
        )

    return variants

from typing import Set, Dict, List

# Kannada Vowels
HRASVA_SWARA: Set[str] = {"ಅ", "ಇ", "ಉ", "ಋ", "ಎ", "ಒ"}
DEERGHA_SWARA: Set[str] = {"ಆ", "ಈ", "ಊ", "ಏ", "ಐ", "ಓ", "ಔ"}
ALL_SWARAS: Set[str] = HRASVA_SWARA | DEERGHA_SWARA

# Dependent Vowel Signs (Matras)
HRASVA_MATRAS: Set[str] = {"\u0CBF", "\u0CC1", "\u0CC3", "\u0CC6", "\u0CCA"}  # ಿ, ು, ೃ, ೆ, ೊ
DEERGHA_MATRAS: Set[str] = {"\u0CBE", "\u0CC0", "\u0CC2", "\u0CC7", "\u0CC8", "\u0CCB", "\u0CCC"} # ಾ, ೀ, ೂ, ೇ, ೈ, ೋ, ೌ
ALL_MATRAS: Set[str] = HRASVA_MATRAS | DEERGHA_MATRAS

# Consonants - Vargeeya
ALPAPRANA: Set[str] = {"ಕ", "ಗ", "ಚ", "ಜ", "ಟ", "ಡ", "ತ", "ದ", "ಪ", "ಬ"}
MAHAPRANA: Set[str] = {"ಖ", "ಘ", "ಛ", "ಝ", "ಠ", "ಢ", "ಥ", "ಧ", "ಫ", "ಭ"}
ANUNASIKA: Set[str] = {"ಙ", "ಞ", "ಣ", "ನ", "ಮ"}

# Consonants - Avargeeya
AVARGEEYA: Set[str] = {"ಯ", "ರ", "ಲ", "ವ", "ಶ", "ಷ", "ಸ", "ಹ", "ಳ"}
ALL_VYANJANAS: Set[str] = ALPAPRANA | MAHAPRANA | ANUNASIKA | AVARGEEYA

# Alpaprana to Mahaprana mapping (e.g. k -> kh, g -> gh)
ASPIRATION_MAP: Dict[str, str] = {
    "ಕ": "ಖ", "ಗ": "ಘ",
    "ಚ": "ಛ", "ಜ": "ಝ",
    "ಟ": "ಠ", "ಡ": "ಢ",
    "ತ": "ಥ", "ದ": "ಧ",
    "ಪ": "ಫ", "ಬ": "ಭ",
}
REVERSE_ASPIRATION_MAP: Dict[str, str] = {v: k for k, v in ASPIRATION_MAP.items()}

# Short to Long Vowel Mapping
VOWEL_LENGTHENING_MAP: Dict[str, str] = {
    "ಅ": "ಆ", "ಇ": "ಈ", "ಉ": "ಊ", "ಎ": "ಏ", "ಒ": "ಓ",
    "\u0CBF": "\u0CC0",  # ಿ -> ೀ
    "\u0CC1": "\u0CC2",  # ು -> ೂ
    "\u0CC6": "\u0CC7",  # ೆ -> ೇ
    "\u0CCA": "\u0CCB",  # ೊ -> ೋ
}
REVERSE_VOWEL_LENGTHENING_MAP: Dict[str, str] = {v: k for k, v in VOWEL_LENGTHENING_MAP.items()}

# Matra to Independent Swara Mapping
MATRA_TO_SWARA: Dict[str, str] = {
    "": "ಅ",
    "\u0CBE": "ಆ",
    "\u0CBF": "ಇ",
    "\u0CC0": "ಈ",
    "\u0CC1": "ಉ",
    "\u0CC2": "ಊ",
    "\u0CC3": "ಋ",
    "\u0CC6": "ಎ",
    "\u0CC7": "ಏ",
    "\u0CC8": "ಐ",
    "\u0CCA": "ಒ",
    "\u0CCB": "ಓ",
    "\u0CCC": "ಔ",
}
SWARA_TO_MATRA: Dict[str, str] = {v: k for k, v in MATRA_TO_SWARA.items() if k != ""}

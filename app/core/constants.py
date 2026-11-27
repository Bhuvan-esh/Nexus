from enum import Enum

class LanguageCode(str, Enum):
    KANNADA = "kn"
    ROMANIZED_KANNADA = "kn-Latn"
    ENGLISH = "en"
    CODE_MIXED = "mixed"
    UNKNOWN = "unknown"

class ConfidenceTier(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

class ActionTier(str, Enum):
    ACCEPT = "accept"
    ALTERNATIVES = "alternatives"
    MANUAL_VERIFICATION = "manual_verification"

# Unicode Kannada Constants (U+0C80 - U+0CFF)
KANNADA_RANGE_START = 0x0C80
KANNADA_RANGE_END = 0x0CFF

KANNADA_ANUSVARA = "\u0C82"   # ಂ
KANNADA_VISARGA = "\u0C83"    # ಃ
KANNADA_VIRAMA = "\u0CCD"     # ್ (Halant)
KANNADA_AVAGRAHA = "\u0CBD"   # ಽ

# Zero Width Characters
ZWJ = "\u200D"
ZWNJ = "\u200C"

# Confidence Thresholds
THRESHOLD_HIGH = 0.85
THRESHOLD_MEDIUM = 0.50

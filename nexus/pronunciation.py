"""Small, inspectable English spelling-pattern recognizer.

These patterns are spelling heuristics, not a full English pronunciation model.
"""

import re


_PATTERNS = (
    ("consonant", "sch", "/sk/"),
    ("consonant", "tch", "/ch/"),
    ("consonant", "tion", "/shun/"),
    ("consonant", "ch", "/ch/"),
    ("consonant", "sh", "/sh/"),
    ("consonant", "th", "/th/"),
    ("consonant", "ph", "/f/"),
    ("consonant", "wh", "/w/"),
    ("consonant", "ck", "/k/"),
    ("consonant", "ng", "/ng/"),
    ("consonant", "qu", "/kw/"),
    ("vowel", "ee", "long e"),
    ("vowel", "oo", "long oo"),
    ("vowel", "ea", "often long e"),
    ("vowel", "ai", "long a"),
    ("vowel", "ay", "long a"),
    ("vowel", "ou", "ow-like vowel"),
    ("vowel", "ow", "ow-like vowel"),
    ("vowel", "oi", "oy-like vowel"),
    ("vowel", "oy", "oy-like vowel"),
    ("vowel", "oa", "long o"),
    ("vowel", "au", "aw-like vowel"),
    ("vowel", "ew", "yoo-like vowel"),
    ("vowel", "ie", "variable vowel"),
    ("vowel", "igh", "long i"),
    ("vowel", "ough", "highly variable spelling"),
    ("vowel", "er", "r-colored vowel"),
    ("vowel", "ar", "r-colored vowel"),
    ("vowel", "or", "r-colored vowel"),
    ("vowel", "ur", "r-colored vowel"),
)


def analyze_pronunciation(word: str) -> list[str]:
    """Describe configured vowel/consonant combinations found in a word."""
    cleaned = word.lower().replace("'", "")
    findings: list[str] = []
    for group, spelling, sound in _PATTERNS:
        if re.search(re.escape(spelling), cleaned):
            findings.append(f"{group} combination '{spelling}' ({sound})")
    if len(cleaned) > 2 and cleaned.endswith("e") and cleaned[-2].isalpha():
        findings.append("possible silent final 'e' (spelling heuristic)")
    if not findings:
        findings.append("no configured multi-letter pattern; individual-letter rules will be used")
    return findings


def pronunciation_patterns(word: str) -> list[str]:
    """Return just the matched spelling patterns for ranking diagnostics."""
    details = analyze_pronunciation(word)
    return [item.split(" '")[1].split("'")[0] for item in details if " combination '" in item]

"""Input checks for the NEXUS transliteration pipeline."""

import re


_SUPPORTED_INPUT = re.compile(r"^[A-Za-z0-9\s.,!?;:'\"()\[\]{}-]*$")


def validate_input(text: str) -> tuple[bool, str]:
    """Return whether text is non-empty and uses supported characters.

    The prototype accepts ASCII Latin letters, digits, whitespace, and common
    sentence punctuation. Other scripts and symbols are reported as unsupported.
    """
    if text is None or not text.strip():
        return False, "Input rejected: input is empty."

    if not _SUPPORTED_INPUT.fullmatch(text):
        unsupported = sorted({char for char in text if not _SUPPORTED_INPUT.fullmatch(char)})
        details = ", ".join(f"{char!r} (U+{ord(char):04X})" for char in unsupported)
        return False, f"Input rejected: unsupported character(s): {details}."

    return True, "Input accepted"

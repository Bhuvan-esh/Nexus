"""Sentence reconstruction and Kannada Unicode normalization."""

import unicodedata

if __package__:
    from .tokenizer import Token
else:
    from tokenizer import Token


def reconstruct_sentence(
    tokens: list[Token], selections: dict[int, dict[str, object]]
) -> str:
    """Rebuild token order and punctuation, then normalize to Unicode NFC."""
    pieces: list[str] = []
    for index, token in enumerate(tokens):
        if token.preceding_space and pieces:
            pieces.append(" ")
        if token.kind == "word":
            value = str(selections[index]["text"])
        else:
            value = token.text
        pieces.append(value)
    return unicodedata.normalize("NFC", "".join(pieces))

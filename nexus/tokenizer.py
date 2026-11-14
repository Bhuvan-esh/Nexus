"""Tokenize normalized text while retaining punctuation spacing."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Token:
    text: str
    kind: str
    preceding_space: bool = False


_TOKEN_PATTERN = re.compile(r"[a-z]+(?:'[a-z]+)*|[0-9]+|[.,!?;:'\"()\[\]{}-]")


def tokenize(text: str) -> list[Token]:
    """Return word, number, and punctuation tokens in original order."""
    tokens: list[Token] = []
    previous_end = 0
    for match in _TOKEN_PATTERN.finditer(text):
        value = match.group(0)
        if value[0].isalpha():
            kind = "word"
        elif value[0].isdigit():
            kind = "number"
        else:
            kind = "punctuation"
        tokens.append(Token(value, kind, bool(text[previous_end:match.start()])))
        previous_end = match.end()
    return tokens


def token_values(tokens: list[Token]) -> list[str]:
    """Return plain token values for readable pipeline diagnostics."""
    return [token.text for token in tokens]

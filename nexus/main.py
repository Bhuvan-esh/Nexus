"""Terminal entry point that connects all NEXUS pipeline stages."""

import sys

if __package__:
    from .candidate_generation import generate_candidates, load_dictionary
    from .candidate_ranking import select_candidate
    from .normalization import normalize_text
    from .postprocessing import reconstruct_sentence
    from .pronunciation import analyze_pronunciation, pronunciation_patterns
    from .tokenizer import token_values, tokenize
    from .validation import validate_input
else:
    from candidate_generation import generate_candidates, load_dictionary
    from candidate_ranking import select_candidate
    from normalization import normalize_text
    from postprocessing import reconstruct_sentence
    from pronunciation import analyze_pronunciation, pronunciation_patterns
    from tokenizer import token_values, tokenize
    from validation import validate_input


def run_pipeline(text: str) -> str | None:
    """Run all nine stages on one sentence and print each actual result."""
    print(f"INPUT:\n{text}")

    accepted, validation_message = validate_input(text)
    print(f"\nVALIDATION:\n{validation_message}")
    if not accepted:
        return None

    normalized = normalize_text(text)
    print(f"\nNORMALIZATION:\n{normalized}")

    tokens = tokenize(normalized)
    print(f"\nTOKENIZATION:\n{token_values(tokens)}")

    dictionary = load_dictionary()
    analyses: dict[int, list[str]] = {}
    pattern_lists: dict[int, list[str]] = {}
    word_tokens = [(index, token) for index, token in enumerate(tokens) if token.kind == "word"]

    print("\nPRONUNCIATION ANALYSIS:")
    if not word_tokens:
        print("No English word tokens found.")
    for index, token in word_tokens:
        analyses[index] = analyze_pronunciation(token.text)
        pattern_lists[index] = pronunciation_patterns(token.text)
        print(f"{token.text}: " + "; ".join(analyses[index]))

    generated: dict[int, list[dict[str, object]]] = {}
    print("\nCANDIDATE GENERATION:")
    if not word_tokens:
        print("No word candidates to generate.")
    for index, token in word_tokens:
        generated[index] = generate_candidates(token.text, dictionary)
        rendered = "; ".join(
            f"{', '.join(candidate['sources'])} -> {candidate['text']}"
            for candidate in generated[index]
        )
        print(f"{token.text}: {rendered}")

    selections: dict[int, dict[str, object]] = {}
    print("\nCANDIDATE SELECTION:")
    if not word_tokens:
        print("No word candidates to select.")
    for index, token in word_tokens:
        selected = select_candidate(generated[index], len(pattern_lists[index]))
        selections[index] = selected
        source_label = ", ".join(selected["sources"])
        qualifier = "" if "dictionary" in selected["sources"] else "; approximate unknown-word fallback"
        print(f"{token.text} -> {selected['text']} (score {selected['score']}, {source_label}{qualifier})")

    reconstructed = reconstruct_sentence(tokens, selections)
    print(f"\nPOST-PROCESSING:\n{reconstructed}")
    print(f"\nFINAL OUTPUT:\n{reconstructed}")
    return reconstructed


def main() -> None:
    """Read one sentence from terminal input and run the pipeline."""
    # Kannada output must remain printable when stdout is redirected on Windows.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    try:
        text = input("Enter English text: ")
    except EOFError:
        text = ""
    run_pipeline(text)


if __name__ == "__main__":
    main()

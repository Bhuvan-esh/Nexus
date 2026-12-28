"""[v1.0 copy: exact-whitespace expectation for one case] Mixed-language routing cases through the real production pipeline (real PRISM step 9000).

For each case: input, expected properties (which words must be transliterated,
which text must be preserved verbatim and in order), actual output, and
per-check results. Run from the NEXUS root:

    TESTING=1 .venv/bin/python <this file> <out.json>
"""
import json
import os
import re
import sys

sys.path.insert(0, os.getcwd())
from app.pipeline.orchestrator import orchestrator  # noqa: E402

K = re.compile(r"[ಀ-೿]")
L = re.compile(r"[A-Za-z]")
CASES = [
    ("pure_kannada", "ಕನ್ನಡ ನಾಡಿನ ಜನತೆಗೆ ನಮಸ್ಕಾರಗಳು", [], ["ಕನ್ನಡ ನಾಡಿನ ಜನತೆಗೆ ನಮಸ್ಕಾರಗಳು"]),
    ("pure_english", "Priya opened her laptop", ["Priya", "opened", "her", "laptop"], []),
    ("kannada_with_one_english_name", "ನಿನ್ನೆ ಸಂಜೆ ನಮ್ಮ ಊರಿನ ದೇವಸ್ಥಾನದಲ್ಲಿ ನಡೆದ ಕಾರ್ಯಕ್ರಮಕ್ಕೆ Rahul ಕುಟುಂಬ ಸಮೇತ ಬಂದಿದ್ದರು",
     ["Rahul"], ["ನಿನ್ನೆ ಸಂಜೆ ನಮ್ಮ ಊರಿನ ದೇವಸ್ಥಾನದಲ್ಲಿ ನಡೆದ ಕಾರ್ಯಕ್ರಮಕ್ಕೆ ", " ಕುಟುಂಬ ಸಮೇತ ಬಂದಿದ್ದರು"]),
    ("kannada_with_multiple_english_words", "ನಾನು Google ಮತ್ತು Microsoft ನಲ್ಲಿ ಕೆಲಸ ಮಾಡಿದೆ",
     ["Google", "Microsoft"], ["ನಾನು ", " ಮತ್ತು ", " ನಲ್ಲಿ ಕೆಲಸ ಮಾಡಿದೆ"]),
    ("code_switching", "Today is a good day ಎಂದು ಹೇಳಬಹುದು", ["Today", "is", "a", "good", "day"], [" ಎಂದು ಹೇಳಬಹುದು"]),
    ("english_in_kannada_punctuation", "ಅವರು (Einstein) ಹೇಳಿದರು: \"Relativity\" ಮುಖ್ಯ!",
     ["Einstein", "Relativity"], ["ಅವರು (", ") ಹೇಳಿದರು: \"", "\" ಮುಖ್ಯ!"]),
    ("numbers_and_symbols", "2024ರಲ್ಲಿ Infosys ಷೇರು 12.5% ಏರಿತು, ₹1,500 ಲಾಭ",
     ["Infosys"], ["2024ರಲ್ಲಿ ", " ಷೇರು 12.5% ಏರಿತು, ₹1,500 ಲಾಭ"]),
    ("empty_input", "", [], []),
    # v1.0 contract: whitespace is preserved exactly (v0 expected the collapsed normalized form).
    ("repeated_spaces_and_newlines", "  ನಮಸ್ಕಾರ   Ravi \n\n ಹೇಗಿದ್ದೀರಿ  ", ["Ravi"], ["  ನಮಸ್ಕಾರ   ", " \n\n ಹೇಗಿದ್ದೀರಿ  "]),
    ("proper_nouns_and_abbreviations", "ಡಾ. Sudha Murty ಅವರು ISRO ಮತ್ತು NASA ಬಗ್ಗೆ ಮಾತನಾಡಿದರು",
     ["Sudha", "Murty", "ISRO", "NASA"], ["ಡಾ. ", " ಅವರು ", " ಮತ್ತು ", " ಬಗ್ಗೆ ಮಾತನಾಡಿದರು"]),
    ("name_with_attached_kannada_suffix", "Rahulನ ಮನೆ ಎಲ್ಲಿದೆ?", ["Rahul"], ["ನ ಮನೆ ಎಲ್ಲಿದೆ?"]),
    ("url_and_email_in_kannada", "ವಿವರಗಳಿಗೆ https://example.com ಅಥವಾ info@example.com ನೋಡಿ", [],
     ["ವಿವರಗಳಿಗೆ https://example.com ಅಥವಾ info@example.com ನೋಡಿ"]),
]


def main() -> None:
    results = []
    for name, text, words, kept in CASES:
        r = orchestrator.process(text)
        out = r.primary_output
        positions = [out.find(seg) for seg in kept]
        without_protected = re.sub(r"https?://\S+|\S+@\S+", "", out)
        checks = {
            "transliterated_words_match_expected": [w.source for w in r.words] == words,
            "every_transliteration_is_kannada_script": all(K.search(w.kannada) and not L.search(w.kannada) for w in r.words),
            "preserved_segments_verbatim_and_in_order": all(p >= 0 for p in positions) and positions == sorted(positions),
            "no_latin_letters_left_outside_urls_emails": not L.search(without_protected),
            "empty_input_handled": bool(text.strip()) or (out == "" and "empty-input" in r.warnings),
        }
        results.append({
            "case": name, "input": text, "expected_transliterated_words": words, "expected_preserved_segments": kept,
            "actual_output": out, "detected_language": r.detected_language.value, "warnings": r.warnings,
            "actual_words": [{"source": w.source, "kannada": w.kannada, "confidence": w.confidence} for w in r.words],
            "checks": checks, "passed": all(checks.values()),
        })
    summary = {"pipeline": "PipelineOrchestrator.process (production)", "prism_available": orchestrator.coordinator.prism.available,
               "passed": sum(c["passed"] for c in results), "total": len(results), "cases": results}
    with open(sys.argv[1], "w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=1)
    for c in results:
        print(("PASS " if c["passed"] else "FAIL ") + c["case"], "|", repr(c["actual_output"])[:120])
    print(f"{summary['passed']}/{summary['total']} passed; PRISM available: {summary['prism_available']}")


if __name__ == "__main__":
    main()

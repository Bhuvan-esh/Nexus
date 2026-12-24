"""Mine English->Kannada transliteration pairs, with context, from PRISM's corpus.

Kannada writers often gloss a transliterated loanword or name with its English
source in parentheses: ``ಕಂಪ್ಯೂಟರ್ (Computer)``. Those glosses are human-written
English->Kannada pairs together with real Kannada sentence context.

Outputs (all derived from PRISM's document-level splits, so nothing crosses):

* ``data/stair/attested_lexicon.json`` -- from the corpus *train* split only:
  English word -> Kannada spellings with attestation counts. STAIR uses this.
* ``eval/data/translit_train.jsonl`` -- from the corpus *train* split; training
  data for the optional PRISM ranking fine-tuning (never used for evaluation).
* ``eval/data/translit_dev.jsonl``  -- from the corpus *validation* split, used
  to choose PRISM scoring settings and to tune fusion weights.
* ``eval/data/translit_test.jsonl`` -- from the corpus *test* split, used only
  for the final report.

A gloss is kept only when the Kannada word's consonant skeleton matches the
English word's (``phonetic_key.skeleton_similarity >= 0.7``). This filter is
independent of the NEXUS phonetic engine, so it does not bias the evaluation
towards Engine 1; it rejects translations such as ``ಗಣಕಯಂತ್ರ (Computer)``.

Silver-standard caveat: pairs are human-written but were not individually
verified. ``eval/data/translit_test_reviewed.jsonl`` records a manually
reviewed sample and its measured precision.

Usage::

    python eval/build_transliteration_sets.py --corpus ../PRISM/data/processed_v2
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.pipeline.structural_intelligence.retrieval.phonetic_key import is_plausible_transliteration, skeleton_similarity  # noqa: E402

GLOSS = re.compile(r"\(\s*([A-Za-z][A-Za-z .'\-]{0,48}?)\s*\)")
KANNADA_WORD = re.compile(r"^[ಀ-೿‌‍]+$")
TRAILING_PUNCT = "-–—:,;\"'‘’“”ಃ"  # visarga is used as a colon in datelines
MIN_SIMILARITY = 0.7
MAX_CONTEXT_WORDS = 40
# Common Kannada case/plural suffixes. A gloss is treated as an inflected form
# (and dropped) when removing one of these makes the skeleton match better.
CASE_SUFFIXES = sorted(
    [
        "ಗಳನ್ನು", "ಗಳಲ್ಲಿ", "ಗಳಿಗೆ", "ಗಳಿಂದ", "ಗಳು", "ಗಳ", "ಯಲ್ಲಿ", "ದಲ್ಲಿ", "ನಲ್ಲಿ",
        "ರಲ್ಲಿ", "ಲ್ಲಿ", "ಯನ್ನು", "ವನ್ನು", "ನನ್ನು", "ರನ್ನು", "ನ್ನು", "ದಿಂದ", "ಯಿಂದ",
        "ನಿಂದ", "ರಿಂದ", "ಇಂದ", "ಕ್ಕೆ", "ಗೆ", "ಯ", "ದ", "ನ", "ರ", "ವು", "ರು",
    ],
    key=len,
    reverse=True,
)


def is_inflected(english: str, kannada: str) -> bool:
    base = skeleton_similarity(english, kannada)
    for suffix in CASE_SUFFIXES:
        if kannada.endswith(suffix) and len(kannada) > len(suffix) + 1:
            stem = kannada[: -len(suffix)]
            if skeleton_similarity(english, stem) > base:
                return True
            # Genitive -ದ/-ನ/-ರ after a word ending in -a (Kannada -> ಕನ್ನಡದ).
            if suffix in ("ದ", "ನ", "ರ") and english.lower().endswith("a") and len(stem) >= 2:
                return True
            # Genitive -ಯ after an English final -y/-ie (company -> ಕಂಪನಿಯ).
            if suffix == "ಯ" and english.lower().endswith(("y", "ie")) and stem.endswith("ಿ"):
                return True
    return False


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def lexicon_key(english: str) -> str:
    """Acronyms keep their case (AT -> ಎಟಿ must not answer the word "at");
    every other word is case-folded."""
    return english if english.isupper() and len(english) <= 6 else english.lower()


def extract(paragraph: str) -> list[dict]:
    """Return word-aligned gloss pairs found in one paragraph."""
    found = []
    for match in GLOSS.finditer(paragraph):
        english_words = [w for w in re.split(r"[ \-]+", match.group(1).strip()) if w]
        if not english_words or len(english_words) > 4:
            continue
        before = paragraph[: match.start()].rstrip()
        kannada_tokens = before.split()
        if len(kannada_tokens) < len(english_words):
            continue
        tail = [t.strip(TRAILING_PUNCT) for t in kannada_tokens[-len(english_words):]]
        if not all(KANNADA_WORD.match(t or "x") for t in tail):
            continue
        left_tokens = kannada_tokens[: -len(english_words)]
        right_text = paragraph[match.end():].strip()
        # Remove any further English glosses from the context.
        right_text = GLOSS.sub("", right_text)
        left_text = GLOSS.sub("", " ".join(left_tokens))
        for offset, (en, kn) in enumerate(zip(english_words, tail)):
            if len(en) < 2 or not en.isalpha() or len(kn) < 2:
                continue
            similarity = skeleton_similarity(en, kn)
            if not is_plausible_transliteration(en, kn, MIN_SIMILARITY) or is_inflected(en, kn):
                continue
            left = left_text.split() + tail[:offset]
            right = tail[offset + 1:] + right_text.split()
            found.append(
                {
                    "english": en,
                    "english_lower": lexicon_key(en),
                    "kannada": _nfc(kn),
                    "left_context": _nfc(" ".join(left[-MAX_CONTEXT_WORDS:])),
                    "right_context": _nfc(" ".join(right[:MAX_CONTEXT_WORDS])),
                    "gloss_phrase": match.group(1).strip(),
                    "skeleton_similarity": round(similarity, 3),
                }
            )
    return found


def iter_paragraphs(path: Path):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line and "(" in line:
                yield line


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--corpus", type=Path, default=ROOT.parent / "PRISM" / "data" / "processed_v2")
    parser.add_argument("--lexicon-out", type=Path, default=ROOT / "data" / "stair" / "attested_lexicon.json")
    parser.add_argument("--eval-dir", type=Path, default=ROOT / "eval" / "data")
    parser.add_argument("--max-per-word", type=int, default=3, help="cap examples per English word in dev/test")
    args = parser.parse_args()

    manifest = json.loads((args.corpus / "manifest.json").read_text(encoding="utf-8"))

    # 1. Attested lexicon from the train split.
    counts: dict[str, Counter] = defaultdict(Counter)
    surface: dict[str, Counter] = defaultdict(Counter)
    for paragraph in iter_paragraphs(args.corpus / "train.txt"):
        for pair in extract(paragraph):
            counts[pair["english_lower"]][pair["kannada"]] += 1
            surface[pair["english_lower"]][pair["english"]] += 1
    lexicon = {}
    for english, spellings in counts.items():
        total = sum(spellings.values())
        kept = {kn: c for kn, c in spellings.most_common() if c >= 2 or c / total >= 0.5}
        if kept:
            lexicon[english] = {
                "spellings": kept,
                "total": total,
                "surface_forms": dict(surface[english].most_common(3)),
            }
    args.lexicon_out.parent.mkdir(parents=True, exist_ok=True)
    args.lexicon_out.write_text(
        json.dumps(
            {
                "schema": "nexus-attested-lexicon-v1",
                "description": "English->Kannada spellings attested as '<Kannada> (<English>)' glosses in the PRISM corpus train split. Human-written, not individually verified.",
                "corpus_train_sha256": manifest["splits"]["train"]["sha256"],
                "min_skeleton_similarity": MIN_SIMILARITY,
                "inflection_filter": "drop when stripping a case suffix improves skeleton similarity",
                "keep_rule": "count >= 2 or share >= 0.5 of the word's attestations",
                "entries": dict(sorted(lexicon.items())),
            },
            ensure_ascii=False,
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"attested lexicon: {len(lexicon)} English words from train split")

    # 1b. Kannada word-frequency lexicon from the train split (STAIR lexical evidence).
    frequencies: Counter = Counter()
    kannada_token = re.compile(r"[\u0C80-\u0CFF\u200c\u200d]+")
    with (args.corpus / "train.txt").open(encoding="utf-8") as handle:
        for line in handle:
            for token in kannada_token.findall(line):
                token = token.replace("\u200c", "").replace("\u200d", "").rstrip("ಃ")
                if len(token) >= 2:
                    frequencies[token] += 1
    frequency_path = args.lexicon_out.parent / "kannada_word_frequencies.tsv.gz"
    kept_types = 0
    import gzip

    with gzip.open(frequency_path, "wt", encoding="utf-8", compresslevel=9) as handle:
        handle.write(f"# Kannada word frequencies (count >= 3) from PRISM corpus train split sha256={manifest['splits']['train']['sha256']}\n")
        for word, count in frequencies.most_common():
            if count < 3:
                break
            handle.write(f"{_nfc(word)}\t{count}\n")
            kept_types += 1
    print(f"kannada word frequencies: {kept_types} types (count >= 3) of {len(frequencies)}")

    # 2. Dev and test sets from the validation and test splits.
    args.eval_dir.mkdir(parents=True, exist_ok=True)
    for split, name in (("train", "translit_train"), ("validation", "translit_dev"), ("test", "translit_test")):
        per_word: Counter = Counter()
        seen: set[str] = set()
        rows = []
        for paragraph in iter_paragraphs(args.corpus / f"{split}.txt"):
            for pair in extract(paragraph):
                key = f"{pair['english_lower']}|{pair['kannada']}|{pair['left_context'][-60:]}"
                if key in seen or per_word[pair["english_lower"]] >= args.max_per_word:
                    continue
                seen.add(key)
                per_word[pair["english_lower"]] += 1
                pair["id"] = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
                pair["in_attested_lexicon"] = pair["english_lower"] in lexicon
                pair["corpus_split"] = split
                rows.append(pair)
        path = args.eval_dir / f"{name}.jsonl"
        with path.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        in_lex = sum(r["in_attested_lexicon"] for r in rows)
        print(f"{name}: {len(rows)} examples, {len(per_word)} English types, {in_lex} with word in attested lexicon")


if __name__ == "__main__":
    main()

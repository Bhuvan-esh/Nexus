"""Candidate-recall analysis and missing-candidate taxonomy (evaluation only).

For each labelled (English, Kannada) example the phonetic engine and STAIR
generate candidates exactly as in production (``TriBranchCoordinator.candidates``).
Recall is measured for the full phonetic list, the PRISM-scored top-7, STAIR,
and the fused candidate list. Every miss is assigned to a taxonomy category by
checking which *neutralization* makes some candidate equal to the gold
spelling (vowel length, retroflex/dental, aspiration, final vowel, ...); the
first matching category in ``CATEGORIES`` order wins.

Only the given data file is read (dev or train). Test and gold sets are never
opened (the CLI refuses their paths).

Usage::

    python eval/candidate_analysis.py --data eval/data/translit_dev.jsonl --out <dir>
    python eval/candidate_analysis.py --data eval/data/translit_train.jsonl --sample 3000 --out <dir>
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FORBIDDEN = ("translit_test", "prism_ranking_test", "dataset.json", "kannada_benchmark")

VIRAMA, ANUSVARA, ZWNJ, ZWJ = "್", "ಂ", "‌", "‍"
CASE_SUFFIXES = sorted(["ಗಳನ್ನು", "ಗಳಲ್ಲಿ", "ಗಳಿಗೆ", "ಗಳಿಂದ", "ಗಳು", "ಗಳ", "ಯಲ್ಲಿ", "ದಲ್ಲಿ", "ನಲ್ಲಿ", "ರಲ್ಲಿ",
                        "ಲ್ಲಿ", "ಯನ್ನು", "ವನ್ನು", "ನನ್ನು", "ರನ್ನು", "ನ್ನು", "ದಿಂದ", "ಯಿಂದ", "ನಿಂದ", "ಕ್ಕೆ",
                        "ಗೆ", "ಯ", "ದ", "ನ", "ರ", "ವು", "ರು"], key=len, reverse=True)


def canonical(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).replace(ZWNJ, "").replace(ZWJ, "").split())


def _sub(pairs):
    table = {}
    for src, dst in pairs:
        table[src] = dst
    return lambda s: "".join(table.get(ch, ch) for ch in s)


_LENGTH = _sub([("ಾ", ""), ("ೀ", "ಿ"), ("ೂ", "ು"), ("ೇ", "ೆ"), ("ೋ", "ೊ"), ("ಆ", "ಅ"), ("ಈ", "ಇ"), ("ಊ", "ಉ"), ("ಏ", "ಎ"), ("ಓ", "ಒ")])
_RETRO = _sub([("ಟ", "ತ"), ("ಡ", "ದ"), ("ಣ", "ನ"), ("ಳ", "ಲ"), ("ಠ", "ಥ"), ("ಢ", "ಧ"), ("ಷ", "ಶ")])
_ASPIR = _sub([("ಖ", "ಕ"), ("ಘ", "ಗ"), ("ಛ", "ಚ"), ("ಝ", "ಜ"), ("ಠ", "ಟ"), ("ಢ", "ಡ"), ("ಥ", "ತ"), ("ಧ", "ದ"),
               ("ಫ", "ಪ"), ("ಭ", "ಬ")])
_SIBIL = _sub([("ಶ", "ಸ"), ("ಷ", "ಸ"), ("ಜ", "ಸ"), ("ಝ", "ಸ")])
_VOWEL_QUALITY = _sub([("ೆ", "ಿ"), ("ೇ", "ಿ"), ("ೊ", "ು"), ("ೋ", "ು"), ("ಎ", "ಇ"), ("ಏ", "ಇ"), ("ಒ", "ಉ"), ("ಓ", "ಉ"),
                       ("ಾ", ""), ("ೀ", "ಿ"), ("ೂ", "ು"), ("ೈ", "ಿ"), ("ೌ", "ು")])


def _anusvara(s: str) -> str:
    return re.sub(f"[ನಣಮಙಞ]{VIRAMA}(?=[ಕ-ಹ])", ANUSVARA, s).replace("ಮ್", ANUSVARA) if s else s


def _final_vowel(s: str) -> str:
    s = re.sub(f"[ಾ-ೌ]$", "", s)
    return s[:-1] if s.endswith(VIRAMA) else s


def _ya(s: str) -> str:
    return s.replace("್ಯಾ", "ಾ").replace("್ಯ", "").replace("್ಯೂ", "ೂ")


def _gemination(s: str) -> str:
    return re.sub(f"([ಕ-ಹ]){VIRAMA}\\1", r"\1", s)


def _strip_suffix(s: str) -> list[str]:
    return [s[: -len(x)] for x in CASE_SUFFIXES if s.endswith(x) and len(s) > len(x) + 1]


def _vowels_only(s: str) -> str:
    return _VOWEL_QUALITY(_LENGTH(s))


CATEGORIES = [
    # (name, description, gold->key, cand->key)
    ("vowel_length", "differs only in vowel length (short vs long)", _LENGTH, _LENGTH),
    ("retroflex_dental", "differs only in retroflex vs dental (ಟ/ತ ಡ/ದ ಣ/ನ ಳ/ಲ ಷ/ಶ)", _RETRO, _RETRO),
    ("aspiration", "differs only in aspiration (ಥ/ತ ಧ/ದ ಭ/ಬ ...)", _ASPIR, _ASPIR),
    ("sibilant_z", "differs only in s/sh/z (ಸ/ಶ/ಷ/ಜ)", _SIBIL, _SIBIL),
    ("anusvara_nasal", "differs only in anusvara vs nasal+virama (ಂ vs ನ್/ಮ್)", _anusvara, _anusvara),
    ("ya_phala", "differs only in ya-phala (್ಯ, e.g. ಗ್ಯಾ vs ಗಾ)", _ya, _ya),
    ("gemination", "differs only in doubled consonants (ನ್ನ vs ನ)", _gemination, _gemination),
    ("final_vowel", "differs only in the word-final vowel / virama (Kannada -u/-a endings)", _final_vowel, _final_vowel),
    ("length_and_place", "vowel length plus retroflex/aspiration combined",
     lambda s: _ASPIR(_RETRO(_LENGTH(s))), lambda s: _ASPIR(_RETRO(_LENGTH(s)))),
    ("vowel_quality", "differs in vowel quality/length only (reduced English vowels, spelling pronunciation)",
     _vowels_only, _vowels_only),
    ("vowels_and_consonant_place", "vowel quality plus consonant place/aspiration/sibilant",
     lambda s: _SIBIL(_ASPIR(_RETRO(_vowels_only(s)))), lambda s: _SIBIL(_ASPIR(_RETRO(_vowels_only(s))))),
]


def categorize(gold: str, candidates: list[str]) -> str:
    stems = _strip_suffix(gold)
    if any(stem in candidates for stem in stems):
        return "inflected_gold"
    for name, _, gkey, ckey in CATEGORIES:
        g = gkey(gold)
        if any(ckey(c) == g for c in candidates):
            return name
    for stem in stems:
        for name, _, gkey, ckey in CATEGORIES:
            if any(ckey(c) == gkey(stem) for c in candidates):
                return "inflected_gold"
    return "other"


def analyze(data: Path, sample: int, seed: int, unique_pairs: bool):
    from app.pipeline.structural_intelligence.coordinator import PRISM_PHONETIC_CANDIDATES, TriBranchCoordinator
    from app.pipeline.structural_intelligence.attention.prism_adapter import PrismAdapter, PrismConfig
    from app.pipeline.postprocessor.fusion import CandidateFusion

    coordinator = TriBranchCoordinator(prism=PrismAdapter(PrismConfig(enabled=False)))
    rows = [json.loads(line) for line in data.read_text(encoding="utf-8").splitlines() if line.strip()]
    if unique_pairs:
        seen, unique = set(), []
        for row in rows:
            key = (row["english"].lower(), canonical(row["kannada"]))
            if key not in seen:
                seen.add(key)
                unique.append(row)
        rows = unique
    if sample and len(rows) > sample:
        rows = random.Random(seed).sample(rows, sample)
    results = []
    started = time.perf_counter()
    for row in rows:
        gold = canonical(row["kannada"])
        evaluation = coordinator.candidates(row["english"])
        phonetic = list(dict.fromkeys(canonical(t) for t, _ in evaluation.rule_candidates))
        stair = list(dict.fromkeys(canonical(r.canonical_kannada) for r in evaluation.retrieval_candidates))
        fused = [canonical(c["text"]) for c in CandidateFusion.fuse(evaluation, use_prism=False)]
        pool = phonetic + [s for s in stair if s not in phonetic]
        results.append({
            "id": row.get("id"), "english": row["english"], "gold": gold,
            "in_attested_lexicon": row.get("in_attested_lexicon"),
            "pronunciation_source": evaluation.phonetic.pronunciation_source if evaluation.phonetic else None,
            "n_phonetic": len(phonetic), "n_stair": len(stair),
            "gold_in_phonetic": gold in phonetic, "gold_in_phonetic_top7": gold in phonetic[:PRISM_PHONETIC_CANDIDATES],
            "gold_phonetic_rank": phonetic.index(gold) + 1 if gold in phonetic else None,
            "gold_in_stair": gold in stair, "gold_in_pool": gold in pool,
            "fused_rank_no_prism": fused.index(gold) + 1 if gold in fused else None,
            "category_pool": None if gold in pool else categorize(gold, pool),
            "category_phonetic": None if gold in phonetic else categorize(gold, phonetic),
            "phonetic_candidates": phonetic, "stair_candidates": stair,
        })
    return results, time.perf_counter() - started


def summarize(results):
    n = len(results)
    def rate(key):
        return round(sum(1 for r in results if r[key]) / n, 4) if n else None
    summary = {
        "examples": n,
        "recall_pool": rate("gold_in_pool"),
        "recall_phonetic_all": rate("gold_in_phonetic"),
        "recall_phonetic_top7": rate("gold_in_phonetic_top7"),
        "recall_stair": rate("gold_in_stair"),
        "mean_phonetic_candidates": round(sum(r["n_phonetic"] for r in results) / n, 2) if n else None,
        "mean_pool_size": round(sum(len(set(r["phonetic_candidates"]) | set(r["stair_candidates"])) for r in results) / n, 2) if n else None,
        "missing_pool_by_category": dict(Counter(r["category_pool"] for r in results if r["category_pool"]).most_common()),
        "missing_phonetic_by_category": dict(Counter(r["category_phonetic"] for r in results if r["category_phonetic"]).most_common()),
    }
    for flag in (True, False):
        subset = [r for r in results if r["in_attested_lexicon"] is flag]
        if subset:
            summary[f"recall_pool_{'in' if flag else 'out_of'}_lexicon"] = round(sum(r["gold_in_pool"] for r in subset) / len(subset), 4)
            summary[f"recall_phonetic_{'in' if flag else 'out_of'}_lexicon"] = round(sum(r["gold_in_phonetic"] for r in subset) / len(subset), 4)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--label", default=None)
    parser.add_argument("--sample", type=int, default=0)
    parser.add_argument("--seed", type=int, default=13)
    parser.add_argument("--unique-pairs", action="store_true")
    args = parser.parse_args()
    if any(f in str(args.data.resolve()) for f in FORBIDDEN):
        raise SystemExit(f"refusing to read protected evaluation data: {args.data}")
    results, seconds = analyze(args.data, args.sample, args.seed, args.unique_pairs)
    label = args.label or args.data.stem
    args.out.mkdir(parents=True, exist_ok=True)
    summary = {"data": str(args.data), "label": label, "seconds": round(seconds, 1), **summarize(results),
               "categories": {name: desc for name, desc, _, _ in CATEGORIES} | {
                   "inflected_gold": "gold carries a Kannada case/plural suffix (not producible by a transliterator)",
                   "other": "no single neutralization explains the difference (label noise, translation, multiple differences)"}}
    (args.out / f"{label}_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (args.out / f"{label}_per_example.jsonl").open("w", encoding="utf-8") as handle:
        for row in results:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "categories"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

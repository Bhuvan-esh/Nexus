"""Build the reviewed_v1 annotation layer for eval/data/translit_dev.jsonl (proposals only).

* Reads (never writes) the dev file, the STAIR attested lexicon, the corpus frequency list and the
  step-9000 error-analysis outputs. Writes only into this directory and refuses to overwrite files.
* Every proposed Kannada spelling cites where it was OBSERVED (original label, system output,
  generated candidate, STAIR attestation, another dev gold). Nothing is invented; corpus frequency is
  recorded as information only and never decides validity.
* All entries start as ``pending_expert_review``. Reviewed fields stay null until a Kannada-language
  reviewer fills them in.

Usage (from Nexus-main):  .venv/bin/python -B data/evaluation/reviewed_v1/build_annotations.py
"""
from __future__ import annotations

import csv, gzip, hashlib, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEXUS = HERE.parents[2]
DEV = NEXUS / "eval/data/translit_dev.jsonl"
LEXICON = NEXUS / "data/stair/attested_lexicon.json"
FREQ = NEXUS / "data/stair/kannada_word_frequencies.tsv.gz"
RUN = Path.home() / "Desktop/PRISM/artifacts/eval/prism-s-v1/fusion_step9000_baseline/run_20261225T224307"
PER_EXAMPLE = RUN / "pipeline_eval/per_example.jsonl"
ERRORS = RUN / "error_analysis/errors_detail.json"
VERSION = "reviewed_v1"
OUTPUTS = ("annotations.jsonl", "review_sheet.csv", "CHANGELOG.md", "SOURCES.sha256")

# Sources a proposed spelling may cite (checked by validate_annotations.py):
#   original_label | system_output_A | generated_candidate | stair_attested | dev_gold:<id>
P = {
    # ---------------- invalid gold labels (12) ----------------
    "769cc81d26f7": dict(  # Australia
        issue_type="invalid_gold", issue_subtype="corrupted_characters", original_status="invalid_corrupted_characters",
        action="replace_preferred", preferred=("ಆಸ್ಟ್ರೇಲಿಯಾ", ["system_output_A", "stair_attested", "dev_gold:2fba337c6cbe"]),
        variants=[], reason="Original ಆಸ್ಪ್ರೇಲಿಯಾ has ಸ್ಪ್ರ (s-p-r) where the English /str/ requires ಸ್ಟ್ರ; ಟ->ಪ is a recurring "
        "corruption pattern in this corpus. The same English word is labelled ಆಸ್ಟ್ರೇಲಿಯಾ in dev example 2fba337c6cbe (line 96). "
        "The corrupted string also occurs in the corpus (116x), so corruption is systematic; frequency was not used to decide.",
        questions=["Is ಆಸ್ಪ್ರೇಲಿಯಾ ever an accepted spelling, or is it a character-conversion error?"]),
    "78bfa51dcdf0": dict(  # Bagalkote
        issue_type="invalid_gold", issue_subtype="case_ending", original_status="invalid_case_ending",
        action="replace_preferred", preferred=("ಬಾಗಲಕೋಟೆ", ["system_output_A", "stair_attested"]),
        variants=[], reason="Original ಬಾಗಲಕೋಟೆಯ is the base form plus the genitive ending -ಯ; the English token 'Bagalkote' "
        "carries no case/possessive marker, so the transliteration target is the base form.",
        questions=["Confirm the base form is the target, and that ಬಾಗಲಕೋಟೆ is the standard spelling of the place name."]),
    "2b3ea9409f00": dict(  # Darwinism (inflected)
        issue_type="invalid_gold", issue_subtype="case_ending", original_status="invalid_case_ending",
        action="replace_preferred", preferred=("ಡಾರ್ವಿನಿಸಂ", ["dev_gold:670ed8bc050b"]),
        variants=[], reason="Original ಡಾರ್ವಿನಿಸಂನ is ಡಾರ್ವಿನಿಸಂ plus the genitive ending -ನ. The base form is the label of the same "
        "English word in dev example 670ed8bc050b (line 129). Note: the system output ಡಾರ್ವಿನಿಸಮ್ is still wrong under this proposal.",
        questions=["Confirm ಡಾರ್ವಿನಿಸಂ as the base form, and whether ಡಾರ್ವಿನಿಸಮ್ (system output) is also acceptable."]),
    "bc9a983533d4": dict(  # encoding
        issue_type="invalid_gold", issue_subtype="corrupted_characters", original_status="invalid_corrupted_characters",
        action="replace_preferred", preferred=("ಎನ್ಕೋಡಿಂಗ್", ["system_output_A", "generated_candidate"]),
        variants=[], reason="Original ಎನ್ನೋಡಿಂಗ್ reads 'ennoding'; the /k/ of 'encoding' is missing (ಕ->ನ substitution).",
        questions=["Confirm ಎನ್ನೋಡಿಂಗ್ is an error; confirm or supply the standard spelling."]),
    "41c121358d75": dict(  # monoxide
        issue_type="invalid_gold", issue_subtype="corrupted_characters", original_status="invalid_corrupted_characters",
        action="unresolved", preferred=None, variants=[],
        reason="Original ಮಾನಾಕೈಡ್ lacks the /s/ of 'monoxide' (ಕ್ಸ expected). No observed spelling is proposed: the only STAIR "
        "attestation ಮಾನಾಕ್ಸೆಡ್ (n=1) looks corrupted too, and generated candidates (ಮನಾಕ್ಸೈಡ್, ಮೋನಾಕ್ಸೈಡ್, ಮೋನೋಕ್ಸೈಡ್) "
        "are listed for reference only.",
        questions=["What is the standard Kannada spelling of 'monoxide' (cite a dictionary or style guide if possible)?"]),
    "21e7b856dbc7": dict(  # Petersburg
        issue_type="invalid_gold", issue_subtype="corrupted_characters", original_status="invalid_corrupted_characters",
        action="replace_preferred", preferred=("ಪೀಟರ್ಸ್ಬರ್ಗ್", ["system_output_A", "generated_candidate"]),
        variants=[], reason="Original ಪೀಟರ್ಸ್ಬಗ್ lacks the ರ್ of '-burg' (dropped reph/ra glyph).",
        questions=["Confirm ಪೀಟರ್ಸ್ಬಗ್ is an error and ಪೀಟರ್ಸ್ಬರ್ಗ್ the standard spelling."]),
    "ca8b10460a05": dict(  # Philostratus
        issue_type="invalid_gold", issue_subtype="corrupted_characters", original_status="invalid_corrupted_characters",
        action="unresolved", preferred=None, variants=[],
        reason="Original ಫಿಲಸ್ಟೇಟಸ್ lacks the /r/ of '-stratus' (ಸ್ಟ್ರ expected). No observed candidate is close enough to propose; "
        "generated candidates are listed for reference only.",
        questions=["What is the standard Kannada spelling of the Greek name Philostratus?"]),
    "167d46148715": dict(  # Range
        issue_type="invalid_gold", issue_subtype="translation_not_transliteration", original_status="invalid_translation",
        action="exclude_from_transliteration_metric", preferred=None, variants=[],
        reason="Original ಶ್ರೇಣಿಗೆ is the Kannada word ಶ್ರೇಣಿ ('range, series') with the dative ending -ಗೆ, i.e. a translation, "
        "not a transliteration of 'Range' (dev skeleton_similarity 0.75). Proposed: exclude from the transliteration metric "
        "unless the reviewer supplies a transliteration (system output ರೇಂಜ್ listed for reference).",
        questions=["Exclude this example, or relabel it with a transliteration of 'Range'? If relabelled, which spelling?"]),
    "2dede4bc2b47": dict(  # Schrodinger
        issue_type="invalid_gold", issue_subtype="corrupted_characters", original_status="invalid_corrupted_characters",
        action="replace_preferred", preferred=("ಶ್ರೋಡಿಂಗರ್", ["system_output_A", "generated_candidate"]),
        variants=[], reason="Original ಪ್ರೋಡಿಂಗರ್ starts with /pr/; 'Schrödinger' starts with /ʃr/ (ಶ->ಪ substitution).",
        questions=["Confirm ಪ್ರೋಡಿಂಗರ್ is an error; is ಶ್ರೋಡಿಂಗರ್ the standard spelling, or is another spelling preferred?"]),
    "4da0d68da6d4": dict(  # spondylosis
        issue_type="invalid_gold", issue_subtype="different_word", original_status="invalid_different_word",
        action="exclude_from_transliteration_metric", preferred=None, variants=[],
        reason="Original ಸ್ಪಾಂಡಿಲೈಟಿಸ್ spells 'spondylitis', a different medical term from the English token 'spondylosis' "
        "(dev skeleton_similarity 0.857). Proposed: exclude unless relabelled (system output ಸ್ಪಾಂಡಿಲೋಸಿಸ್ listed for reference).",
        questions=["Exclude, or relabel with a transliteration of 'spondylosis'? If relabelled, which spelling?"]),
    "9e80f9d0ed40": dict(  # spondylosis (second example, same sentence pattern)
        issue_type="invalid_gold", issue_subtype="different_word", original_status="invalid_different_word",
        action="exclude_from_transliteration_metric", preferred=None, variants=[],
        reason="Same as 4da0d68da6d4: the original spells 'spondylitis', not 'spondylosis'.",
        questions=["Decide together with 4da0d68da6d4 (same word, same label)."]),
    "5de3714c7189": dict(  # Varanasi
        issue_type="invalid_gold", issue_subtype="case_ending", original_status="invalid_case_ending",
        action="replace_preferred", preferred=("ವಾರಣಾಸಿ", ["system_output_A", "stair_attested"]),
        variants=[], reason="Original ವಾರಣಾಸಿಯ is the base form plus the genitive ending -ಯ; the English token has no case marker. "
        "STAIR also attests ವಾರಾಣಸಿ (n=1); it is listed for reference only, not proposed.",
        questions=["Confirm the base form; is ವಾರಾಣಸಿ also an accepted spelling of the city name?"]),
    # ---------------- acceptable-variant candidates (12) ----------------
    "8918bf08a453": dict(  # Audio
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="valid",
        action="add_accepted_variant", preferred=("ಆಡಿಯೊ", ["original_label"]), variants=[("ಆಡಿಯೋ", ["system_output_A", "stair_attested"])],
        reason="Original ಆಡಿಯೊ and system output ಆಡಿಯೋ differ only in short/long o (ೊ/ೋ); ಆಡಿಯೋ is attested 5x as a gloss of 'audio'.",
        questions=["Is ಆಡಿಯೋ an accepted spelling of 'audio'?"]),
    "79141a7c6225": dict(  # Conditioning
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="valid",
        action="add_accepted_variant", preferred=("ಕಂಡೀಷನಿಂಗ್", ["original_label"]), variants=[("ಕಂಡಿಷನಿಂಗ್", ["system_output_A", "generated_candidate"])],
        reason="Original ಕಂಡೀಷನಿಂಗ್ and system output ಕಂಡಿಷನಿಂಗ್ differ only in short/long i (ಿ/ೀ).",
        questions=["Is ಕಂಡಿಷನಿಂಗ್ an accepted spelling of 'conditioning'?"]),
    "9890eb867c66": dict(  # Dwikhondito
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="valid",
        action="add_accepted_variant", preferred=("ದ್ವೀಖೋಂದಿತೋ", ["original_label"]), variants=[("ದ್ವಿಖೋಂದಿತೋ", ["system_output_A"])],
        reason="Bengali-origin word. Original ದ್ವೀ- and system output ದ್ವಿ- differ only in short/long i. Neither form occurs in the "
        "corpus frequency list, so there is no usage evidence either way.",
        questions=["Is ದ್ವಿಖೋಂದಿತೋ acceptable for this Bengali word? (needs a reviewer familiar with Bengali-origin names)"]),
    "1d0aca01a252": dict(  # Fernandez
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="valid",
        action="add_accepted_variant", preferred=("ಫರ್ನಾಂಡಿಸ್", ["original_label"]), variants=[("ಫರ್ನಾಂಡೀಸ್", ["system_output_A", "stair_attested"])],
        reason="Original ಫರ್ನಾಂಡಿಸ್ and system output ಫರ್ನಾಂಡೀಸ್ (attested 6x) differ only in short/long i. STAIR also attests "
        "ಫೆರ್ನಾಂಡಿಸ್ (n=2); listed for reference only, not proposed.",
        questions=["Is ಫರ್ನಾಂಡೀಸ್ accepted for the surname Fernandez? Is ಫೆರ್ನಾಂಡಿಸ್?"]),
    "0a5a205bb488": dict(  # Fintech
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="uncertain",
        action="add_accepted_variant", preferred=("ಫೀನ್ಟೆಕ್", ["original_label"]), variants=[("ಫಿನ್ಟೆಕ್", ["system_output_A", "stair_attested", "generated_candidate"])],
        reason="Original ಫೀನ್ಟೆಕ್ and system output ಫಿನ್ಟೆಕ್ differ only in short/long i. The original's long ī does not match "
        "the English short vowel of 'fin-', so its own status is marked uncertain; the reviewer decides which is preferred.",
        questions=["Which is the preferred spelling of 'fintech': ಫೀನ್ಟೆಕ್ or ಫಿನ್ಟೆಕ್? Are both acceptable?"]),
    "594c93d23695": dict(  # isotopic
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="valid",
        action="add_accepted_variant", preferred=("ಐಸೊಟೋಪಿಕ್", ["original_label"]), variants=[("ಐಸೋಟೋಪಿಕ್", ["system_output_A", "generated_candidate"])],
        reason="Original ಐಸೊಟೋಪಿಕ್ and system output ಐಸೋಟೋಪಿಕ್ differ only in short/long o (ೊ/ೋ).",
        questions=["Is ಐಸೋಟೋಪಿಕ್ an accepted spelling of 'isotopic'?"]),
    "398f98a253f5": dict(  # rotational
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="valid",
        action="add_accepted_variant", preferred=("ರೊಟೇಷನಲ್", ["original_label"]), variants=[("ರೋಟೇಷನಲ್", ["generated_candidate"])],
        reason="Original ರೊಟೇಷನಲ್ and the generated candidate ರೋಟೇಷನಲ್ differ only in short/long o. NOTE: the system output "
        "ರಾಷನಲ್ ('rational') is a different word and stays wrong under this proposal.",
        questions=["Is ರೋಟೇಷನಲ್ an accepted spelling of 'rotational'?"]),
    "949cb2707c1b": dict(  # rotational
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="valid",
        action="add_accepted_variant", preferred=("ರೊಟೇಷನಲ್", ["original_label"]), variants=[("ರೋಟೇಷನಲ್", ["generated_candidate"])],
        reason="Same as 398f98a253f5 (system output ರಾಷನಲ್ stays wrong).", questions=["Decide together with 398f98a253f5."]),
    "ec07998748d1": dict(  # rotational
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="valid",
        action="add_accepted_variant", preferred=("ರೊಟೇಷನಲ್", ["original_label"]), variants=[("ರೋಟೇಷನಲ್", ["generated_candidate"])],
        reason="Same as 398f98a253f5 (system output ರಾಷನಲ್ stays wrong).", questions=["Decide together with 398f98a253f5."]),
    "7285b133efdc": dict(  # Shoaib
        issue_type="acceptable_variant", issue_subtype="short_long_vowel", original_status="valid",
        action="add_accepted_variant", preferred=("ಶೊಯೆಬ್", ["original_label"]), variants=[("ಶೋಯೆಬ್", ["system_output_A", "stair_attested"])],
        reason="Original ಶೊಯೆಬ್ and system output ಶೋಯೆಬ್ (attested 2x) differ only in short/long o.",
        questions=["Is ಶೋಯೆಬ್ accepted for the personal name Shoaib?"]),
    "13279ff97e3b": dict(  # Mohan
        issue_type="acceptable_variant", issue_subtype="final_vowel_vs_virama", original_status="valid",
        action="add_accepted_variant", preferred=("ಮೋಹನ", ["original_label"]), variants=[("ಮೋಹನ್", ["system_output_A", "stair_attested", "generated_candidate"])],
        reason="Original ಮೋಹನ (inherent final a) and system output ಮೋಹನ್ (final virama, attested 15x) are two conventions for "
        "the same personal name (context: 'Mohan Gudasimani').",
        questions=["Are both ಮೋಹನ and ಮೋಹನ್ acceptable for this person's name? Is one preferred in this context?"]),
    "fd24ffc825f7": dict(  # Plan
        issue_type="acceptable_variant", issue_subtype="ae_glide", original_status="valid",
        action="add_accepted_variant", preferred=("ಪ್ಲ್ಯಾನ್", ["original_label"]), variants=[("ಪ್ಲಾನ್", ["system_output_A", "stair_attested", "generated_candidate"])],
        reason="Original ಪ್ಲ್ಯಾನ್ (ya-glide for English /æ/) and system output ಪ್ಲಾನ್ (attested 28x; the original is attested 5x) "
        "are two conventions for the English /æ/.",
        questions=["Are both ಪ್ಲ್ಯಾನ್ and ಪ್ಲಾನ್ acceptable spellings of 'plan'?"]),
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    existing = [n for n in OUTPUTS if (HERE / n).exists()]
    if existing:
        sys.exit(f"refusing to overwrite existing outputs {existing}; create reviewed_v2 instead")
    dev_lines = DEV.read_text(encoding="utf-8").splitlines()
    dev = {}
    for n, line in enumerate(dev_lines, 1):
        row = json.loads(line)
        dev[row["id"]] = (n, row)
    lex = {}
    for key, val in json.loads(LEXICON.read_text(encoding="utf-8"))["entries"].items():
        lex.setdefault(key.lower(), {}).update(val["spellings"])
    freq = {}
    with gzip.open(FREQ, "rt", encoding="utf-8") as h:
        for line in h:
            if not line.startswith("#") and "\t" in line:
                word, count = line.rstrip("\n").split("\t")
                freq[word] = int(count)
    sysout = {json.loads(l)["id"]: json.loads(l) for l in PER_EXAMPLE.read_text(encoding="utf-8").splitlines()}
    errors = {e["id"]: e for e in json.loads(ERRORS.read_text(encoding="utf-8"))}

    by_english = {}
    for i, (n, row) in dev.items():
        by_english.setdefault(row["english"].lower(), []).append(i)

    entries = []
    for k, (dev_id, p) in enumerate(sorted(P.items(), key=lambda kv: dev[kv[0]][0]), 1):
        line_no, row = dev[dev_id]
        err = errors[dev_id]
        out = sysout[dev_id]["A_predicted"]
        observed = [t for t, _ in err["phonetic"]]
        spellings = sorted({s for s in [row["kannada"], out] + ([p["preferred"][0]] if p["preferred"] else []) + [v for v, _ in p["variants"]]})
        accepted = ([p["preferred"][0]] if p["preferred"] else []) + [v for v, _ in p["variants"]]
        entries.append({
            "annotation_id": f"rv1-{k:04d}",
            "dataset_version": VERSION,
            "dev_id": dev_id,
            "source": {"file": "eval/data/translit_dev.jsonl", "line": line_no},
            "original_english": row["english"],
            "original_kannada": row["kannada"],
            "gloss_phrase": row.get("gloss_phrase"),
            "context_left": row["left_context"][-120:],
            "context_right": row["right_context"][:80],
            "skeleton_similarity": row.get("skeleton_similarity"),
            "issue_type": p["issue_type"],
            "issue_subtype": p["issue_subtype"],
            "system_output_A": out,
            "proposed": {
                "original_label_status": p["original_status"],
                "action": p["action"],
                "preferred_spelling": p["preferred"][0] if p["preferred"] else None,
                "preferred_spelling_sources": p["preferred"][1] if p["preferred"] else [],
                "accepted_variants": [{"spelling": v, "sources": s} for v, s in p["variants"]],
                "correction_reason": p["reason"],
                "system_output_A_matches_proposal": out in accepted,
            },
            "evidence": {
                "stair_attested_spellings_for_english": lex.get(row["english"].lower(), {}),
                "corpus_frequency": {s: freq.get(s, 0) for s in spellings},
                "corpus_frequency_note": "informational only; frequency never decides validity (see guidelines section 2)",
                "generated_candidates_reference": observed[:6],
            },
            "related_dev_examples": [i for i in by_english[row["english"].lower()] if i != dev_id],
            "requires_kannada_expert": True,
            "expert_questions": p["questions"],
            "reviewed": {"original_label_status": None, "preferred_spelling": None, "accepted_variants": None,
                         "correction_reason": None, "exclude_from_metric": None},
            "reviewer_status": "pending_expert_review",
            "reviewer": {"name": None, "date": None, "notes": None},
        })

    with open(HERE / "annotations.jsonl", "x", encoding="utf-8") as h:
        for e in entries:
            h.write(json.dumps(e, ensure_ascii=False) + "\n")

    with open(HERE / "review_sheet.csv", "x", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["annotation_id", "dev_id", "dev_line", "english", "original_kannada", "system_output_A", "context",
                    "issue_type", "issue_subtype", "proposed_action", "proposed_original_status", "proposed_preferred_spelling",
                    "proposed_accepted_variants", "proposed_reason", "expert_questions",
                    "REVIEWER_original_label_status", "REVIEWER_preferred_spelling", "REVIEWER_accepted_variants",
                    "REVIEWER_exclude_from_metric(yes/no)", "REVIEWER_correction_reason", "REVIEWER_status", "REVIEWER_name", "REVIEWER_date", "REVIEWER_notes"])
        for e in entries:
            pr = e["proposed"]
            w.writerow([e["annotation_id"], e["dev_id"], e["source"]["line"], e["original_english"], e["original_kannada"], e["system_output_A"],
                        f"{e['context_left'][-60:]} [[{e['original_english']}]] {e['context_right'][:40]}",
                        e["issue_type"], e["issue_subtype"], pr["action"], pr["original_label_status"], pr["preferred_spelling"] or "",
                        " | ".join(v["spelling"] for v in pr["accepted_variants"]), pr["correction_reason"], " / ".join(e["expert_questions"]),
                        "", "", "", "", "", "pending_expert_review", "", "", ""])

    with open(HERE / "CHANGELOG.md", "x", encoding="utf-8") as h:
        h.write("# Change log: reviewed_v1 annotation layer for translit_dev.jsonl\n\n")
        h.write("`translit_dev.jsonl` itself is never modified. Every change is a separate annotation entry. Status values follow ANNOTATION_GUIDELINES.md.\n")
        h.write("**No entry has been approved by a Kannada-language reviewer yet. The dataset is NOT validated.**\n\n")
        h.write("## v1.0-proposed (2026-12-25): proposals generated from the step-9000 dev error analysis\n\n")
        h.write("Source analysis: `PRISM/artifacts/eval/prism-s-v1/fusion_step9000_baseline/run_20261225T224307/error_analysis/`. "
                "Author: assistant (not a Kannada-language reviewer). Reviewer status for all entries: `pending_expert_review`.\n\n")
        h.write("| annotation | dev id (line) | English | original label | proposed action | proposed preferred | proposed added variants | justification |\n|---|---|---|---|---|---|---|---|\n")
        for e in entries:
            pr = e["proposed"]
            h.write(f"| {e['annotation_id']} | {e['dev_id']} ({e['source']['line']}) | {e['original_english']} | {e['original_kannada']} | "
                    f"{pr['action']} | {pr['preferred_spelling'] or '—'} | {', '.join(v['spelling'] for v in pr['accepted_variants']) or '—'} | "
                    f"{pr['correction_reason']} |\n")
        h.write("\n## Reviewer decisions\n\n_None yet._ For each reviewed entry, append: date, reviewer, annotation id, decision "
                "(approved / approved_with_changes / rejected / needs_discussion), final values and reason. Do not edit the proposal rows above.\n")

    sources = [DEV, LEXICON, FREQ, PER_EXAMPLE, ERRORS, Path(__file__).resolve()]
    with open(HERE / "SOURCES.sha256", "x", encoding="utf-8") as h:
        for s in sources:
            h.write(f"{sha(s)}  {s}\n")
    print(f"{len(entries)} annotation entries written to {HERE}")


if __name__ == "__main__":
    main()

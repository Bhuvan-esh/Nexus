"""Integrity checks for the reviewed_v1 annotation layer (read only).

1. The dev file is the one the annotations were built from (SHA-256 in SOURCES.sha256).
2. original_english / original_kannada equal the dev row (same id, same line), byte for byte.
3. Every proposed or reviewed spelling cites at least one source, and every cited source really
   contains that exact spelling (no invented variants). A reviewer may also cite
   "expert:<reference>" for a spelling they supply from a dictionary or style guide.
4. Status values are from the allowed vocabularies (ANNOTATION_GUIDELINES.md, section 9).
5. Reviewed fields stay null until reviewer_status is approved / approved_with_changes, and an
   approval needs a reviewer name and date.
The dataset is reported as validated only if every entry is approved by a named reviewer.

Usage (from Nexus-main):  .venv/bin/python -B data/evaluation/reviewed_v1/validate_annotations.py
Exit code 0 = no integrity errors (this does NOT mean validated).
"""
from __future__ import annotations

import hashlib, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEXUS = HERE.parents[2]
ORIGINAL_STATUS = {"valid", "uncertain", "invalid_corrupted_characters", "invalid_case_ending", "invalid_translation", "invalid_different_word"}
ACTIONS = {"replace_preferred", "add_accepted_variant", "exclude_from_transliteration_metric", "unresolved", "keep_original"}
REVIEWER_STATUS = {"pending_expert_review", "approved", "approved_with_changes", "rejected", "needs_discussion"}
APPROVED = {"approved", "approved_with_changes"}


def main() -> int:
    errors: list[str] = []
    recorded = {}
    for line in (HERE / "SOURCES.sha256").read_text(encoding="utf-8").splitlines():
        digest, path = line.split("  ", 1)
        recorded[Path(path).name] = (digest, Path(path))
    dev_path = NEXUS / "eval/data/translit_dev.jsonl"
    if hashlib.sha256(dev_path.read_bytes()).hexdigest() != recorded["translit_dev.jsonl"][0]:
        errors.append("translit_dev.jsonl changed since the annotations were built")
    dev_lines = dev_path.read_text(encoding="utf-8").splitlines()
    dev = {json.loads(l)["id"]: (n, json.loads(l)) for n, l in enumerate(dev_lines, 1)}
    lex = {}
    for key, val in json.loads((NEXUS / "data/stair/attested_lexicon.json").read_text(encoding="utf-8"))["entries"].items():
        lex.setdefault(key.lower(), set()).update(val["spellings"])
    sysout = {json.loads(l)["id"]: json.loads(l)["A_predicted"] for l in recorded["per_example.jsonl"][1].read_text(encoding="utf-8").splitlines()}
    generated = {e["id"]: {t for t, _ in e["phonetic"]} for e in json.loads(recorded["errors_detail.json"][1].read_text(encoding="utf-8"))}

    def check_source(entry, spelling, source, where):
        eid, row = entry["dev_id"], dev[entry["dev_id"]][1]
        if source == "original_label":
            ok = spelling == row["kannada"]
        elif source == "system_output_A":
            ok = spelling == sysout.get(eid)
        elif source == "generated_candidate":
            ok = spelling in generated.get(eid, set())
        elif source == "stair_attested":
            ok = spelling in lex.get(row["english"].lower(), set())
        elif source.startswith("dev_gold:"):
            other = dev.get(source.split(":", 1)[1])
            ok = bool(other) and other[1]["kannada"] == spelling and other[1]["english"].lower() == row["english"].lower()
        elif source.startswith("expert:") and len(source) > 7:
            ok = True  # reviewer-supplied reference; recorded, not machine-checkable
        else:
            ok = False
        if not ok:
            errors.append(f"{entry['annotation_id']} {where}: '{spelling}' not found in cited source '{source}'")

    entries = [json.loads(l) for l in (HERE / "annotations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    ids = [e["annotation_id"] for e in entries]
    if len(set(ids)) != len(ids) or len({e["dev_id"] for e in entries}) != len(entries):
        errors.append("duplicate annotation_id or dev_id")
    for e in entries:
        aid = e["annotation_id"]
        line, row = dev.get(e["dev_id"], (None, None))
        if row is None:
            errors.append(f"{aid}: dev_id {e['dev_id']} not in dev file"); continue
        if line != e["source"]["line"] or row["english"] != e["original_english"] or row["kannada"] != e["original_kannada"]:
            errors.append(f"{aid}: original labels/line differ from translit_dev.jsonl")
        pr, rv = e["proposed"], e["reviewed"]
        if pr["original_label_status"] not in ORIGINAL_STATUS or pr["action"] not in ACTIONS:
            errors.append(f"{aid}: invalid proposed status/action")
        if pr["preferred_spelling"]:
            if not pr["preferred_spelling_sources"]:
                errors.append(f"{aid}: proposed preferred spelling without source")
            for s in pr["preferred_spelling_sources"]:
                check_source(e, pr["preferred_spelling"], s, "proposed.preferred")
        for v in pr["accepted_variants"]:
            if not v["sources"]:
                errors.append(f"{aid}: proposed variant without source")
            for s in v["sources"]:
                check_source(e, v["spelling"], s, "proposed.variant")
        if e["reviewer_status"] not in REVIEWER_STATUS:
            errors.append(f"{aid}: invalid reviewer_status")
        filled = any(rv.get(k) is not None for k in rv)
        if e["reviewer_status"] in APPROVED:
            if not (e["reviewer"].get("name") and e["reviewer"].get("date")):
                errors.append(f"{aid}: approval without reviewer name/date")
            if rv.get("original_label_status") not in ORIGINAL_STATUS:
                errors.append(f"{aid}: approved entry needs reviewed.original_label_status")
            for item in ([rv["preferred_spelling"]] if isinstance(rv.get("preferred_spelling"), dict) else []) + list(rv.get("accepted_variants") or []):
                if not item.get("sources"):
                    errors.append(f"{aid}: reviewed spelling '{item.get('spelling')}' without source")
                for s in item.get("sources", []):
                    check_source(e, item["spelling"], s, "reviewed")
        elif filled:
            errors.append(f"{aid}: reviewed fields filled while reviewer_status is {e['reviewer_status']}")

    approved = sum(e["reviewer_status"] in APPROVED for e in entries)
    count = lambda f: {k: sum(1 for e in entries if f(e) == k) for k in sorted({f(e) for e in entries})}
    print(json.dumps({
        "entries": len(entries),
        "requires_kannada_expert": sum(e["requires_kannada_expert"] for e in entries),
        "proposed_action": count(lambda e: e["proposed"]["action"]),
        "proposed_original_label_status": count(lambda e: e["proposed"]["original_label_status"]),
        "reviewer_status": count(lambda e: e["reviewer_status"]),
        "integrity_errors": errors,
        "validated": approved == len(entries) and not errors,
        "validation_note": f"{approved} of {len(entries)} entries approved by a named Kannada-language reviewer",
    }, ensure_ascii=False, indent=1))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

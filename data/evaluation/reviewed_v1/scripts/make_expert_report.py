"""Generate EXPERT_REVIEW_REPORT.md from annotations.jsonl (read only). All Kannada text is copied from the
annotation file or the dev file, never typed by hand. Refuses to overwrite an existing report unless --force.

Paths resolve from this file's location (<project root>/data/evaluation/reviewed_v1/scripts/), so the script
works from any working directory. See scripts/README.md.
"""
import argparse
import json
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
D = SCRIPT_DIR.parent                      # data/evaluation/reviewed_v1
PROJECT_ROOT = SCRIPT_DIR.parents[3]       # Nexus-main
DEV = PROJECT_ROOT / "eval" / "data" / "translit_dev.jsonl"

ap = argparse.ArgumentParser(description="Generate EXPERT_REVIEW_REPORT.md from annotations.jsonl")
ap.add_argument("--output", type=Path, default=D / "EXPERT_REVIEW_REPORT.md", help="output path (default: reviewed_v1/EXPERT_REVIEW_REPORT.md)")
ap.add_argument("--force", action="store_true", help="overwrite the output file if it exists")
args = ap.parse_args()
OUT = args.output.resolve()
for required in (D / "annotations.jsonl", DEV):
    if not required.is_file():
        raise SystemExit(f"input not found: {required}")
if OUT.exists() and not args.force:
    raise SystemExit(f"refusing to overwrite {OUT}; pass --force to regenerate in place, or --output <path>")
entries = [json.loads(l) for l in (D / "annotations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
dev = {}
for n, l in enumerate(DEV.read_text(encoding="utf-8").splitlines(), 1):
    r = json.loads(l)
    dev[r["id"]] = (n, r)

GROUP = {  # (order, heading, short label for the summary)
    "replace_preferred": (1, "A. Proposed corrections (a replacement spelling is proposed)", "Correction"),
    "unresolved": (2, "B. Proposed corrections without a proposed spelling (expert must supply one)", "Correction, no spelling proposed"),
    "exclude_from_transliteration_metric": (3, "C. Proposed exclusions (label is a translation or a different word)", "Exclusion"),
    "add_accepted_variant": (4, "D. Proposed variant acceptance (original label kept as preferred)", "Variant acceptance"),
}
SUBTYPE = {
    "corrupted_characters": "corrupted characters", "case_ending": "Kannada case ending in the label",
    "translation_not_transliteration": "translation, not a transliteration", "different_word": "label spells a different English word",
    "short_long_vowel": "short / long vowel", "final_vowel_vs_virama": "final inherent vowel vs final virama", "ae_glide": "ya-glide for English /æ/",
}
STATUS = {
    "valid": "valid (proposal only adds a variant)", "uncertain": "uncertain (expert to decide)",
    "invalid_corrupted_characters": "invalid: corrupted characters", "invalid_case_ending": "invalid: contains a case ending",
    "invalid_translation": "invalid: translation", "invalid_different_word": "invalid: different word",
}


def src(s):
    if s == "original_label":
        return "original dev label"
    if s == "system_output_A":
        return "NEXUS step-9000 system output"
    if s == "generated_candidate":
        return "NEXUS phonetic-engine candidate"
    if s == "stair_attested":
        return "STAIR attested lexicon (corpus glosses, not verified)"
    if s.startswith("dev_gold:"):
        i = s.split(":", 1)[1]
        return f"dev label of example `{i}` (dev line {dev[i][0]})"
    return s


entries.sort(key=lambda e: (GROUP[e["proposed"]["action"]][0], e["source"]["line"]))
L = []
w = L.append
w("# Expert review report: NEXUS development labels (reviewed_v1)\n")
w("**For:** a Kannada-language expert reviewer. **Status:** all 24 entries are **PENDING**. Nothing in this report has been approved, "
  "and none of the proposals has been checked by a Kannada speaker. The proposals were prepared by an automated analysis (an AI assistant).\n")
w("**Your task:** for each entry, answer the question(s) and choose a decision. Record answers in `review_sheet.csv` (the `REVIEWER_*` columns) "
  "or in the decision box under each entry. Please follow `ANNOTATION_GUIDELINES.md`. The most relevant sections are noted in each entry.\n")
w("**Please keep in mind:**")
w("* The original dataset is not changed. Your decisions are recorded in a separate annotation layer.")
w("* **Corpus frequency is information, not proof.** The web corpus contains systematic character-conversion errors, so a frequent spelling can be wrong.")
w("* **STAIR attestations** are spellings written next to the English word in the same corpus. They are not verified.")
w("* **Phonetic-engine candidates** are machine output shown for reference. They are *not* proposals unless listed as such.")
w("* If you supply a spelling yourself, note its basis (dictionary, style guide, or your judgement).")
w("* If you are unsure, choose *needs discussion*. That is better than an uncertain approval.\n")
w("Decision options (from the guidelines): **approve** (proposal correct as written) · **approve with changes** (give your values) · "
  "**reject** (original label stands) · **needs discussion**.\n")

w("## Summary of the 24 entries\n")
w("| # | Annotation | Dev line | English | Original Kannada label | Proposal type | Proposed preferred | Proposed added variant(s) |")
w("|---|---|---|---|---|---|---|---|")
for k, e in enumerate(entries, 1):
    p = e["proposed"]
    w(f"| {k} | {e['annotation_id']} | {e['source']['line']} | {e['original_english']} | {e['original_kannada']} | "
      f"{GROUP[p['action']][2]} | {p['preferred_spelling'] or '—'} | {', '.join(v['spelling'] for v in p['accepted_variants']) or '—'} |")
counts = {}
for e in entries:
    counts[GROUP[e["proposed"]["action"]][2]] = counts.get(GROUP[e["proposed"]["action"]][2], 0) + 1
w("\nTotals: " + " · ".join(f"{k}: {v}" for k, v in counts.items()) + f" · **all {len(entries)} pending**.\n")
w("Entries that share a word should be decided together: rotational (3 entries), spondylosis (2 entries).\n")

GUIDE = {"corrupted_characters": "§7", "case_ending": "§5", "translation_not_transliteration": "§6", "different_word": "§6",
         "short_long_vowel": "§3", "final_vowel_vs_virama": "§4, §8", "ae_glide": "§4"}
current = None
for k, e in enumerate(entries, 1):
    p, ev = e["proposed"], e["evidence"]
    g = GROUP[p["action"]]
    if g[1] != current:
        current = g[1]
        w(f"\n---\n\n## {current}\n")
    w(f"### {k}. {e['original_english']} ({e['annotation_id']})\n")
    w("| | |\n|---|---|")
    w(f"| English source word | **{e['original_english']}** |")
    w(f"| Original Kannada reference | **{e['original_kannada']}** |")
    w(f"| Proposal type | **{g[2]}** (`{p['action']}`) |")
    w(f"| Proposed preferred spelling | {('**' + p['preferred_spelling'] + '**  (source: ' + '; '.join(src(s) for s in p['preferred_spelling_sources']) + ')') if p['preferred_spelling'] else 'none proposed'} |")
    w(f"| Proposed accepted variant(s) | {'<br>'.join('**' + v['spelling'] + '**  (source: ' + '; '.join(src(s) for s in v['sources']) + ')' for v in p['accepted_variants']) or 'none proposed'} |")
    w(f"| Issue | {SUBTYPE.get(e['issue_subtype'], e['issue_subtype'])}; proposed status of the original: {STATUS[p['original_label_status']]} |")
    w(f"| NEXUS system output | {e['system_output_A']}  ({'matches the proposal' if p['system_output_A_matches_proposal'] else 'does NOT match the proposal'}) |")
    w(f"| Dev record | id `{e['dev_id']}`, `eval/data/translit_dev.jsonl` line {e['source']['line']}; gloss phrase: \"{e['gloss_phrase']}\" |")
    w(f"| Guidelines | {GUIDE.get(e['issue_subtype'], '')} |\n")
    w(f"**Sentence context:** …{e['context_left'][-80:]} **[{e['original_english']}]** {e['context_right'][:60]}…\n")
    w(f"**Why the original label is questionable:** {p['correction_reason']}\n")
    w("**Evidence (with source):**")
    stair = ev["stair_attested_spellings_for_english"]
    w("* STAIR attested lexicon (unverified corpus glosses): "
      + (", ".join(f"{s} ×{c}" for s, c in stair.items()) if stair else f"no entry for '{e['original_english']}'"))
    w("* Corpus frequency (information only, not proof): " + ", ".join(f"{s} = {c}" for s, c in ev["corpus_frequency"].items()))
    if e["related_dev_examples"]:
        w("* Other dev examples with the same English word: " + "; ".join(
            f"`{i}` (line {dev[i][0]}) labelled {dev[i][1]['kannada']}" for i in e["related_dev_examples"]))
    w("* NEXUS phonetic-engine candidates (machine output, for reference only, not proposals): " + ", ".join(ev["generated_candidates_reference"]))
    if e["skeleton_similarity"] is not None and e["skeleton_similarity"] < 1:
        w(f"* Dev-set consonant-skeleton similarity between label and English word: {e['skeleton_similarity']} (below 1.0, a hint of mismatch, not proof)")
    w("")
    w("**Question(s) for the Kannada expert:**")
    for q in e["expert_questions"]:
        w(f"* {q}")
    w("")
    w(f"**Reviewer decision (pending):** ☐ approve ☐ approve with changes ☐ reject ☐ needs discussion  \n"
      f"Preferred spelling: ____________  Accepted variants: ____________  Exclude from metric: ☐ yes ☐ no  \n"
      f"Reason / notes: ____________  Reviewer: ________  Date: ________\n")

w("\n---\n\n## After the review")
w("1. Decisions are copied into the `reviewed` block of `annotations.jsonl` by a maintainer (not by editing this report). The entry's `reviewer_status` is set, and one line per decision is appended to `CHANGELOG.md`.")
w("2. `validate_annotations.py` checks every decision. The dataset is called *reviewed* only when all 24 entries are approved or approved with changes by a named reviewer.")
w("3. This report is a reading aid generated from `annotations.jsonl`. If they ever disagree, `annotations.jsonl` is authoritative.")
with open(OUT, "w" if args.force else "x", encoding="utf-8") as h:
    h.write("\n".join(L) + "\n")
print("written", OUT, len(entries), "entries")

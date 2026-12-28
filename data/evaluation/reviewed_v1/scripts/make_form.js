// Build the Kannada expert review form (.docx) from annotations.jsonl (read only).
// All Kannada text is copied from the data; nothing is typed by hand. No decision is pre-filled.
// Paths resolve from this file (<project root>/data/evaluation/reviewed_v1/scripts/). See scripts/README.md.
//
// Usage:  node make_form.js [--output <path>] [--force]
//   default output: reviewed_v1/KANNADA_EXPERT_REVIEW_FORM.docx; an existing file is never overwritten without --force.
// Requires the npm package "docx" (built and checked with 9.21.0), e.g. via NODE_PATH; see README.
const fs = require("fs");
const path = require("path");

const SCRIPT_DIR = __dirname;
const REVIEWED = path.resolve(SCRIPT_DIR, "..");                    // data/evaluation/reviewed_v1
const PROJECT_ROOT = path.resolve(SCRIPT_DIR, "..", "..", "..", ".."); // Nexus-main
const ANNOTATIONS = path.join(REVIEWED, "annotations.jsonl");
const REPORT = path.join(REVIEWED, "EXPERT_REVIEW_REPORT.md");
const DEV = path.join(PROJECT_ROOT, "eval", "data", "translit_dev.jsonl");
const DOCX_VERSION_CHECKED = "9.21.0";

const argv = process.argv.slice(2);
let OUT = path.join(REVIEWED, "KANNADA_EXPERT_REVIEW_FORM.docx");
let FORCE = false;
for (let i = 0; i < argv.length; i++) {
  if (argv[i] === "--force") FORCE = true;
  else if (argv[i] === "--output" && argv[i + 1]) OUT = path.resolve(argv[++i]);
  else { console.error(`unknown argument: ${argv[i]}\nusage: node make_form.js [--output <path>] [--force]`); process.exit(2); }
}
for (const f of [ANNOTATIONS, REPORT, DEV]) if (!fs.existsSync(f)) { console.error(`input not found: ${f}`); process.exit(1); }
if (fs.existsSync(OUT) && !FORCE) { console.error(`refusing to overwrite ${OUT}; pass --force to regenerate in place, or --output <path>`); process.exit(1); }

let docx;
try { docx = require("docx"); } catch (err) {
  console.error('npm package "docx" not found. Install it outside the project and point NODE_PATH at it (see scripts/README.md).');
  process.exit(1);
}
try {
  const v = JSON.parse(fs.readFileSync(path.join(path.dirname(require.resolve("docx")), "..", "package.json"), "utf8")).version;
  if (v !== DOCX_VERSION_CHECKED) console.error(`warning: docx ${v} found; the form was built with ${DOCX_VERSION_CHECKED}`);
} catch (_) { /* version check is informational only */ }
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  AlignmentType, HeadingLevel, PageBreak, Header, Footer, PageNumber, LevelFormat, HeightRule, VerticalAlign,
} = docx;

// Entries in the order of the summary table of EXPERT_REVIEW_REPORT.md, with the labels of related dev examples
// (same logic as the original Python export step).
const order = [...fs.readFileSync(REPORT, "utf8").matchAll(/^\| \d+ \| (rv1-\d{4}) \|/gm)].map((m) => m[1]);
const byId = {};
for (const line of fs.readFileSync(ANNOTATIONS, "utf8").split("\n")) if (line.trim()) { const a = JSON.parse(line); byId[a.annotation_id] = a; }
const dev = {};
fs.readFileSync(DEV, "utf8").split("\n").forEach((line, n) => { if (line.trim()) { const r = JSON.parse(line); dev[r.id] = [n + 1, r.kannada]; } });
const E = order.map((id) => {
  const a = byId[id];
  if (!a) { console.error(`annotation ${id} listed in the report but missing from annotations.jsonl`); process.exit(1); }
  a.related = a.related_dev_examples.map((x) => ({ id: x, line: dev[x][0], label: dev[x][1] }));
  return a;
});
if (E.length !== Object.keys(byId).length || new Set(order).size !== order.length) {
  console.error(`entry mismatch: ${order.length} in report table, ${Object.keys(byId).length} in annotations.jsonl`); process.exit(1);
}

const LATIN = "Arial";
const KN = "Noto Sans Kannada";
const PAGE_W = 11906, MARGIN = 1080;            // A4, 0.75 in margins
const W = PAGE_W - 2 * MARGIN;                   // 9746 DXA content width
const LABEL_W = 2700, VALUE_W = W - LABEL_W;
const AI_FILL = "E8EEF7", AI_HEAD = "3B5B8C";     // blue-grey: AI suggestion
const EX_FILL = "FFFFFF", EX_HEAD = "2E7D4F";     // green header, white cells: expert decision
const SRC_HEAD = "555555", SRC_FILL = "F4F4F4";   // neutral: source data

const KN_RE = /[ಀ-೿‌‍]+/g;
// Split text into Kannada / non-Kannada runs so each gets a font that has its glyphs.
function runs(text, opts = {}) {
  const out = [];
  let last = 0;
  for (const m of String(text).matchAll(KN_RE)) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), font: LATIN, ...opts }));
    out.push(new TextRun({ text: m[0], font: { ascii: KN, hAnsi: KN, cs: KN, eastAsia: KN }, ...opts }));
    last = m.index + m[0].length;
  }
  if (last < text.length || out.length === 0) out.push(new TextRun({ text: text.slice(last), font: LATIN, ...opts }));
  return out;
}
const P = (text, o = {}) => new Paragraph({ children: runs(text, o.run || {}), spacing: { after: o.after ?? 80 }, ...o.para });
const border = { style: BorderStyle.SINGLE, size: 4, color: "999999" };
const borders = { top: border, bottom: border, left: border, right: border };
const cellMargins = { top: 70, bottom: 70, left: 110, right: 110 };

function cell(children, width, fill, opts = {}) {
  return new TableCell({
    children: Array.isArray(children) ? children : [children], width: { size: width, type: WidthType.DXA },
    shading: fill ? { fill, type: ShadingType.CLEAR, color: "auto" } : undefined, borders, margins: cellMargins,
    verticalAlign: VerticalAlign.TOP, ...opts,
  });
}
function headRow(text, color, keep = false) {
  return new TableRow({ tableHeader: false, cantSplit: true, children: [cell(
    P(text, { run: { bold: true, color: "FFFFFF", size: 21 }, after: 0, para: { keepNext: keep } }), W, color, { columnSpan: 2 })] });
}
function kvRow(label, valueParas, fill, minHeight, keep = false) {
  return new TableRow({ cantSplit: true, height: minHeight ? { value: minHeight, rule: HeightRule.ATLEAST } : undefined, children: [
    cell(P(label, { run: { bold: true, size: 19 }, after: 0, para: { keepNext: keep } }), LABEL_W, fill),
    cell(valueParas.length ? valueParas : [P("", { after: 0, para: { keepNext: keep } })], VALUE_W, fill === EX_FILL ? EX_FILL : fill),
  ] });
}
const table = (rows) => new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [LABEL_W, VALUE_W], rows });
const bullet = (text, o = {}) => new Paragraph({ children: runs(text, o), numbering: { reference: "bullets", level: 0 }, spacing: { after: 40 } });

const TYPE = { replace_preferred: "Correction", unresolved: "Correction (no spelling proposed; expert to supply)",
  exclude_from_transliteration_metric: "Exclusion from the transliteration metric", add_accepted_variant: "Variant acceptance (original label kept as preferred)" };
const SRC = (s) => s === "original_label" ? "original dev label" : s === "system_output_A" ? "NEXUS system prediction"
  : s === "generated_candidate" ? "NEXUS phonetic-engine candidate" : s === "stair_attested" ? "STAIR lexicon (unverified corpus glosses)"
  : s.startsWith("dev_gold:") ? `dev label of example ${s.slice(9)}` : s;

const children = [];
// ---------------------------------------------------------------- front matter
children.push(new Paragraph({ heading: HeadingLevel.TITLE, children: runs("NEXUS development labels: Kannada expert review form") }));
children.push(P("Annotation set reviewed_v1 · 24 entries · STATUS: ALL PENDING. No entry has been approved; no expert decision has been made yet.", { run: { bold: true, color: "B00020" } }));
children.push(new Paragraph({ heading: HeadingLevel.HEADING_1, children: runs("How to use this form") }));
[
  "Each entry is one example from the NEXUS development set: an English word inside a Kannada sentence, with the Kannada label currently used for scoring.",
  "Read the source data and the AI suggestion, then answer the question(s). Record your decision only in the green EXPERT DECISION table.",
  "The AI suggestion was produced by an automated analysis (an AI assistant). It has not been checked by a Kannada speaker and may be wrong. Please do not approve it without checking.",
  "Corpus counts and STAIR lexicon entries come from a web corpus that contains character-conversion errors. They are information, not proof.",
  "If you write a spelling yourself, please note its basis in Comments (dictionary, style guide, or your own judgement).",
  "If you are unsure, tick Needs discussion. That is better than an uncertain approval.",
  "Detailed rules: ANNOTATION_GUIDELINES.md (short/long vowels, orthographic variants, case endings, translation vs transliteration, corrupted characters, Indian names).",
].forEach((t) => children.push(bullet(t)));
children.push(new Paragraph({ heading: HeadingLevel.HEADING_1, children: runs("Colour key") }));
children.push(new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [LABEL_W, VALUE_W], rows: [
  new TableRow({ children: [cell(P("SOURCE DATA", { run: { bold: true, color: "FFFFFF" }, after: 0 }), LABEL_W, SRC_HEAD),
    cell(P("Facts from the dataset and the NEXUS system output. Not a suggestion.", { after: 0 }), VALUE_W, SRC_FILL)] }),
  new TableRow({ children: [cell(P("AI-GENERATED SUGGESTION", { run: { bold: true, color: "FFFFFF" }, after: 0 }), LABEL_W, AI_HEAD),
    cell(P("Automated proposal for you to check. Not a decision.", { after: 0 }), VALUE_W, AI_FILL)] }),
  new TableRow({ children: [cell(P("EXPERT DECISION", { run: { bold: true, color: "FFFFFF" }, after: 0 }), LABEL_W, EX_HEAD),
    cell(P("To be completed by the Kannada-language reviewer. Left blank on purpose.", { after: 0 }), VALUE_W, EX_FILL)] }),
] }));
children.push(new Paragraph({ heading: HeadingLevel.HEADING_1, children: runs("Decision options") }));
[
  "Approve AI suggestion: the suggestion is correct exactly as written.",
  "Approve with changes: write your own preferred spelling and/or accepted variants.",
  "Reject: the AI suggestion is wrong; the original Kannada label stands.",
  "Needs discussion: you are unsure, or the entry needs a second opinion (e.g. a Bengali-origin word).",
  "Exclude from metric: tick Yes only if the example should not be scored as a transliteration (e.g. the label is a translation), and give the reason.",
].forEach((t) => children.push(bullet(t)));
children.push(P("Entries for the same word should be decided consistently: rotational (3 entries) and spondylosis (2 entries).", { run: { italics: true } }));

// summary table
children.push(new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: true, children: runs("Overview of the 24 entries") }));
const SW = [500, 1100, 1700, 2150, 2150, 2146];
const sRow = (vals, head) => new TableRow({ tableHeader: head, cantSplit: true, children: vals.map((v, i) =>
  cell(P(v, { run: head ? { bold: true, color: "FFFFFF", size: 18 } : { size: 18 }, after: 0 }), SW[i], head ? SRC_HEAD : (i === 5 ? AI_FILL : undefined))) });
children.push(new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: SW, rows: [
  sRow(["#", "ID", "English", "Original Kannada label", "NEXUS prediction", "AI suggestion type"], true),
  ...E.map((e, k) => sRow([String(k + 1), e.annotation_id, e.original_english, e.original_kannada, e.system_output_A,
    TYPE[e.proposed.action].split(" (")[0]], false)),
] }));

// ---------------------------------------------------------------- entries
const BOX = "☐";
E.forEach((e, k) => {
  const p = e.proposed, ev = e.evidence;
  children.push(new Paragraph({ heading: HeadingLevel.HEADING_2, pageBreakBefore: true, children: runs(`Entry ${k + 1} of 24: ${e.original_english} (${e.annotation_id})`) }));
  children.push(P(`Dev example ${e.dev_id}, line ${e.source.line} of eval/data/translit_dev.jsonl · gloss phrase: "${e.gloss_phrase}"`, { run: { size: 18, color: "555555" } }));

  const ctx = new Paragraph({ spacing: { after: 0 }, children: [
    ...runs("…" + e.context_left.slice(-80) + " "), ...runs(`[${e.original_english}]`, { bold: true }), ...runs(" " + e.context_right.slice(0, 60) + "…")] });
  children.push(table([
    headRow("SOURCE DATA (from the dataset and the NEXUS system; not a suggestion)", SRC_HEAD),
    kvRow("English source word", [P(e.original_english, { run: { bold: true, size: 24 }, after: 0 })], SRC_FILL),
    kvRow("Original Kannada label", [P(e.original_kannada, { run: { bold: true, size: 28 }, after: 0 })], SRC_FILL),
    kvRow("NEXUS system prediction", [P(e.system_output_A, { run: { size: 26 }, after: 0 })], SRC_FILL),
    kvRow("Sentence context", [ctx], SRC_FILL),
  ]));
  children.push(P("", { after: 60 }));

  const evid = [];
  const st = ev.stair_attested_spellings_for_english;
  evid.push(bullet("STAIR lexicon (unverified): " + (Object.keys(st).length ? Object.entries(st).map(([s, c]) => `${s} ×${c}`).join(", ") : "no entry"), { size: 19 }));
  evid.push(bullet("Corpus counts (information only, not proof): " + Object.entries(ev.corpus_frequency).map(([s, c]) => `${s} = ${c}`).join(", "), { size: 19 }));
  if (e.related.length) evid.push(bullet("Same English word elsewhere in the dev set: " + e.related.map((r) => `${r.id} (line ${r.line}) labelled ${r.label}`).join("; "), { size: 19 }));
  evid.push(bullet("Machine candidates (reference only, not proposals): " + ev.generated_candidates_reference.join(", "), { size: 19 }));

  children.push(table([
    headRow("AI-GENERATED SUGGESTION (automated, not checked by a Kannada speaker; not a decision)", AI_HEAD),
    kvRow("Suggestion type", [P(TYPE[p.action], { run: { bold: true }, after: 0 })], AI_FILL),
    kvRow("Suggested preferred spelling", [p.preferred_spelling
      ? new Paragraph({ spacing: { after: 0 }, children: [...runs(p.preferred_spelling, { bold: true, size: 26 }),
          ...runs("   (source: " + p.preferred_spelling_sources.map(SRC).join("; ") + ")", { size: 17, color: "555555" })] })
      : P("none suggested", { run: { italics: true }, after: 0 })], AI_FILL),
    kvRow("Suggested accepted variant(s)", p.accepted_variants.length ? p.accepted_variants.map((v) =>
      new Paragraph({ spacing: { after: 0 }, children: [...runs(v.spelling, { bold: true, size: 26 }),
        ...runs("   (source: " + v.sources.map(SRC).join("; ") + ")", { size: 17, color: "555555" })] }))
      : [P("none suggested", { run: { italics: true }, after: 0 })], AI_FILL),
    kvRow("Why the original label may be questionable", [P(p.correction_reason, { run: { size: 19 }, after: 0 })], AI_FILL),
    kvRow("Evidence", evid, AI_FILL),
    kvRow("Question(s) for the expert", e.expert_questions.map((q) => P(q, { run: { bold: true, size: 20 }, after: 40 })), AI_FILL),
  ]));
  children.push(P("", { after: 60, para: { keepNext: true } }));

  // The whole decision table is kept on one page (keepNext on every row but the last).
  const K = { keepNext: true };
  children.push(table([
    headRow("EXPERT DECISION (to be completed by the Kannada-language reviewer)", EX_HEAD, true),
    kvRow("Decision (tick one)", [
      P(`${BOX} Approve AI suggestion    ${BOX} Approve with changes`, { after: 40, para: K }),
      P(`${BOX} Reject (original label stands)    ${BOX} Needs discussion`, { after: 0, para: K })], EX_FILL, undefined, true),
    kvRow("Preferred spelling", [], EX_FILL, 540, true),
    kvRow("Accepted variants", [], EX_FILL, 540, true),
    kvRow("Exclude from metric?", [P(`${BOX} Yes    ${BOX} No`, { after: 0, para: K })], EX_FILL, undefined, true),
    kvRow("Exclusion reason (if Yes)", [], EX_FILL, 480, true),
    kvRow("Comments / basis for your spelling", [], EX_FILL, 760, true),
    kvRow("Reviewer name", [], EX_FILL, 380, true),
    kvRow("Review date", [], EX_FILL, 380),
  ]));
});

// ---------------------------------------------------------------- sign-off
children.push(new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: true, children: runs("Reviewer sign-off") }));
children.push(P("I have reviewed the entries above. The decisions recorded in the EXPERT DECISION tables are my own."));
children.push(table([
  headRow("To be completed by the reviewer", EX_HEAD),
  kvRow("Reviewer name", [], EX_FILL, 480), kvRow("Language background / qualification", [], EX_FILL, 620),
  kvRow("Entries reviewed (e.g. 1–24)", [], EX_FILL, 480), kvRow("Date", [], EX_FILL, 480), kvRow("Signature", [], EX_FILL, 700),
]));
children.push(P(""));
children.push(P("After the review, a maintainer transfers the decisions into annotations.jsonl (with reviewer name and date), appends them to CHANGELOG.md, and runs validate_annotations.py. This form is a working copy; annotations.jsonl is the authoritative record.", { run: { size: 18, color: "555555" } }));

const doc = new Document({
  creator: "NEXUS evaluation (AI-assisted draft)", title: "NEXUS reviewed_v1: Kannada expert review form",
  description: "Pending expert review form for 24 NEXUS development labels; no decisions pre-filled.",
  styles: {
    default: { document: { run: { font: { ascii: LATIN, hAnsi: LATIN, cs: KN, eastAsia: LATIN }, size: 20 } } },
    paragraphStyles: [
      { id: "Title", name: "Title", basedOn: "Normal", next: "Normal", run: { font: LATIN, size: 36, bold: true, color: "1F3A5F" },
        paragraph: { spacing: { before: 0, after: 160 }, keepNext: true } },
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: LATIN, size: 28, bold: true, color: "1F3A5F" },
        paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: LATIN, size: 26, bold: true, color: "1F3A5F" },
        paragraph: { spacing: { before: 0, after: 60 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [{ reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 360, hanging: 240 } } } }] }] },
  sections: [{
    properties: { page: { size: { width: PAGE_W, height: 16838 }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } } },
    headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [
      new TextRun({ text: "NEXUS reviewed_v1 · expert review form · PENDING, no decisions recorded", font: LATIN, size: 16, color: "777777" })] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [
      new TextRun({ children: ["Page ", PageNumber.CURRENT, " of ", PageNumber.TOTAL_PAGES], font: LATIN, size: 16, color: "777777" })] })] }) },
    children,
  }],
});
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf, { flag: FORCE ? "w" : "wx" }); console.log("written", OUT, `(${E.length} entries)`); });

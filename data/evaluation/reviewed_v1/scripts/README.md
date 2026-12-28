# scripts/

## make_expert_report.py
Regenerates `../EXPERT_REVIEW_REPORT.md`, the Kannada-expert reading aid, from `../annotations.jsonl` and
`eval/data/translit_dev.jsonl`. It only reads those files. Every Kannada string in the report is copied from them, never typed by hand.
Paths resolve from the script's own location, so it works from any working directory.

Regenerate in place (from the project root `Nexus-main/`):
```
.venv/bin/python -B data/evaluation/reviewed_v1/scripts/make_expert_report.py --force
```
* Without `--force` the script refuses to overwrite an existing report.
* `--output <path>` writes elsewhere, e.g. to compare with the current report:
  ```
  .venv/bin/python -B data/evaluation/reviewed_v1/scripts/make_expert_report.py --output /tmp/report.md
  cmp /tmp/report.md data/evaluation/reviewed_v1/EXPERT_REVIEW_REPORT.md
  ```
* It uses the Python standard library only.

When to regenerate: after reviewer decisions or proposal fixes are written into `annotations.jsonl`. Note that the report shows the
*proposals* and empty decision boxes; it does not display the `reviewed` block. `annotations.jsonl` is authoritative.
After regenerating, run the validator (it does not read the report):
```
.venv/bin/python -B data/evaluation/reviewed_v1/validate_annotations.py
```

## make_form.js
Generates `../KANNADA_EXPERT_REVIEW_FORM.docx`, the fillable Word form for the Kannada reviewer, from `../annotations.jsonl`.
It takes the entry order from the summary table in `../EXPERT_REVIEW_REPORT.md` and the related labels from `eval/data/translit_dev.jsonl`.
It only reads these files; Kannada text is copied from them, and no decision is pre-filled. Paths resolve from the script's own location.

It needs Node.js and the npm package `docx` (built and checked with **9.21.0**). Install it once, **outside the project**:
```
npm install --prefix ~/.cache/nexus-docx docx@9.21.0
```

Regenerate (from the project root `Nexus-main/`). By default the existing form is **not** overwritten:
```
# write to another file (safe; existing form untouched)
NODE_PATH=~/.cache/nexus-docx/node_modules node data/evaluation/reviewed_v1/scripts/make_form.js --output /tmp/form.docx

# regenerate in place: only when explicitly wanted
NODE_PATH=~/.cache/nexus-docx/node_modules node data/evaluation/reviewed_v1/scripts/make_form.js --force
```
* Without `--force` the script refuses to overwrite an existing file. It exits with a message if `docx` cannot be found.
* The output is identical except for the creation timestamp in `docProps/core.xml`, so compare the content part rather than the file hash:
  ```
  python3 -c "import zipfile,sys; a,b=(zipfile.ZipFile(p).read('word/document.xml') for p in sys.argv[1:]); print('content identical:', a==b)" \
    /tmp/form.docx data/evaluation/reviewed_v1/KANNADA_EXPERT_REVIEW_FORM.docx
  ```
* Regenerate the form after `EXPERT_REVIEW_REPORT.md` is regenerated. Like the report, the form shows the proposals and blank decision fields, not the `reviewed` block.

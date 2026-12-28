"""One-time final held-out test evaluation of NEXUS V1 (evaluation only).

Runs ``eval/pipeline_eval.py`` -- the same production-faithful evaluation used for
the dev results (public ``POST /api/v1/transliterate`` path, real PRISM) -- on
``eval/data/translit_test.jsonl``. ``pipeline_eval.py`` refuses test files to
prevent accidental use during development. This wrapper lifts that guard
only after checking that:

* the PRISM checkpoint, tokenizer, fusion weights, STAIR inputs and test file
  match the frozen SHA-256 values recorded before the run;
* no completed held-out run exists (``artifacts/final_heldout/COMPLETED``).

It never changes source code, weights or data. Results go to a new timestamped
directory under ``artifacts/final_heldout/``, and a COMPLETED marker prevents a
second run.

Usage::

    python eval/final_heldout_eval.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRISM_HOME = Path(os.environ.get("PRISM_HOME", ROOT.parent / "PRISM"))
TEST = ROOT / "eval" / "data" / "translit_test.jsonl"
FINAL_DIR = ROOT / "artifacts" / "final_heldout"
MARKER = FINAL_DIR / "COMPLETED"

FROZEN = {
    PRISM_HOME / "artifacts/prism-s-v1/best.pt": "d53df1b079a91de657649fb76a3f4afd6bde4252596f1a474c691f7172bb8f62",
    PRISM_HOME / "artifacts/tokenizer_v2/prism_kn16k.model": "2a01311ad06fdf15b31e3d67fa4170e0ef47381b0fcf741d6ab799a60a992f56",
    ROOT / "app/core/fusion_weights.json": "2973ad4418233675110c677f140dc751448835e1a08c42280f0817685fae23e7",
    ROOT / "data/stair/attested_lexicon.json": "40c00bd2294c0c1f0f75c582a94b90cbe58d6479b2adabc3cdc794c7ff418861",
    ROOT / "data/stair/kannada_word_frequencies.tsv.gz": "755d2ea54178b92bccf75924c9ad117245a4e081e37c69347e96c6c7b644f712",
    TEST: "9a4a432b0008aae0df502843324aad5da84b2fc6f3e46adafe7519f92c4ac8cf",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if MARKER.exists():
        raise SystemExit(f"held-out evaluation already completed ({MARKER.read_text().strip()}); refusing to run again")
    for path, expected in FROZEN.items():
        actual = sha256(path)
        if actual != expected:
            raise SystemExit(f"frozen input changed, refusing to run: {path.name} {actual[:12]} != {expected[:12]}")
    rows = [l for l in TEST.read_text(encoding="utf-8").splitlines() if l.strip()]
    if len(rows) != 455:
        raise SystemExit(f"expected 455 test examples, found {len(rows)}")

    out = FINAL_DIR / time.strftime("%Y%m%dT%H%M%S")
    if out.exists():
        raise SystemExit(f"output directory exists: {out}")
    sys.path.insert(0, str(ROOT / "eval"))
    import pipeline_eval  # noqa: E402

    pipeline_eval.FORBIDDEN = ()  # deliberate, single final run
    sys.argv = ["pipeline_eval.py", "--data", str(TEST), "--out", str(out)]
    pipeline_eval.main()

    (out / "frozen_inputs.sha256").write_text(
        "".join(f"{sha256(p)}  {p.name}\n" for p in FROZEN), encoding="utf-8")
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    MARKER.write_text(f"{out.name}\n", encoding="utf-8")
    print(f"held-out results: {out}")


if __name__ == "__main__":
    main()

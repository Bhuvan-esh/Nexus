#!/usr/bin/env python3
"""Validate a NEXUS installation: Python, packages, NLTK data, PRISM model, data files.

    python scripts/check_env.py            # full report, exit 1 on any hard failure
    python scripts/check_env.py --json     # machine-readable report
    python scripts/check_env.py --startup  # container start: fail only on hard failures

Hard failures: Python < 3.10, a missing required package, missing STAIR data or
fusion weights, or -- when PRISM_REQUIRED=1 -- any PRISM problem. Without
PRISM_REQUIRED a PRISM problem is a warning: NEXUS then serves the documented
phonetic + STAIR fallback.
"""
from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REQUIRED = ["fastapi", "uvicorn", "pydantic", "pydantic_settings", "dotenv", "cmudict", "g2p_en", "nltk", "numpy"]
PRISM_PACKAGES = ["torch", "sentencepiece", "pyarrow"]
OPTIONAL = ["redis", "bcrypt", "psycopg2", "aiokafka"]
NLTK_RESOURCES = ["taggers/averaged_perceptron_tagger_eng", "corpora/cmudict"]


def version(module) -> str:
    return getattr(module, "__version__", getattr(module, "VERSION", "?"))


def main() -> int:
    as_json, startup = "--json" in sys.argv, "--startup" in sys.argv
    prism_required = os.getenv("PRISM_REQUIRED", "0").lower() in ("1", "true", "yes")
    checks, hard_fail = [], False

    def add(name, ok, detail, hard=True):
        nonlocal hard_fail
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "hard": hard})
        if hard and not ok:
            hard_fail = True

    add("python>=3.10", sys.version_info >= (3, 10), sys.version.split()[0])
    for name in REQUIRED:
        try:
            add(f"package:{name}", True, version(importlib.import_module(name)))
        except Exception as error:
            add(f"package:{name}", False, f"{type(error).__name__}: {error}")
    for name in PRISM_PACKAGES:
        try:
            module = importlib.import_module(name)
            detail = version(module)
            if name == "torch":
                detail += f" (cuda available: {module.cuda.is_available()}, threads: {module.get_num_threads()})"
            add(f"package:{name}", True, detail, hard=prism_required)
        except Exception as error:
            add(f"package:{name}", False, f"{type(error).__name__}: {error}", hard=prism_required)
    for name in OPTIONAL:
        try:
            add(f"optional:{name}", True, version(importlib.import_module(name)), hard=False)
        except Exception:
            add(f"optional:{name}", False, "not installed (optional)", hard=False)
    try:
        import nltk

        missing = []
        for resource in NLTK_RESOURCES:
            try:
                nltk.data.find(resource)
            except LookupError:
                missing.append(resource)
        add("nltk_data", not missing, "ok" if not missing else
            f"missing {missing}: run python -m nltk.downloader -d $NLTK_DATA averaged_perceptron_tagger "
            "averaged_perceptron_tagger_eng cmudict (g2p-en would otherwise download at runtime)")
    except Exception as error:
        add("nltk_data", False, str(error))

    for rel in ("data/stair/attested_lexicon.json", "data/stair/kannada_word_frequencies.tsv.gz",
                "nexus/transliteration_dictionary.json"):
        add(f"file:{rel}", (ROOT / rel).is_file(), "present" if (ROOT / rel).is_file() else "MISSING")
    try:
        from app.pipeline.postprocessor.fusion import WEIGHTS_PATH, FusionWeights

        weights = FusionWeights.load()
        add("fusion_weights", WEIGHTS_PATH.is_file(), f"{WEIGHTS_PATH.name} status={weights.provenance.get('status')}")
    except Exception as error:
        add("fusion_weights", False, f"{type(error).__name__}: {error}")

    # PRISM: code, checkpoint, tokenizer, fingerprint (without loading the full model).
    try:
        from app.pipeline.structural_intelligence.attention.prism_adapter import PrismConfig

        config = PrismConfig()
        add("prism:enabled", config.enabled, "PRISM_ENABLED" if config.enabled else "disabled by PRISM_ENABLED=0",
            hard=prism_required)
        source = config.home / "src" / "prism" / "scoring.py"
        add("prism:source", source.is_file(), f"PRISM_HOME={config.home}", hard=prism_required)
        add("prism:checkpoint", config.checkpoint.is_file(), str(config.checkpoint), hard=prism_required)
        add("prism:tokenizer", config.tokenizer.is_file(), str(config.tokenizer), hard=prism_required)
        if source.is_file():
            # Import PRISM's scoring module exactly as the adapter does: catches any
            # dependency PRISM needs that is missing here (e.g. pyarrow).
            try:
                src = str((config.home / "src").resolve())
                if src not in sys.path:
                    sys.path.insert(0, src)
                importlib.import_module("prism.scoring")
                add("prism:import", True, "prism.scoring imports", hard=prism_required)
            except Exception as error:
                add("prism:import", False, f"{type(error).__name__}: {error}", hard=prism_required)
        if config.checkpoint.is_file() and config.tokenizer.is_file() and source.is_file():
            import hashlib

            import torch

            checkpoint = torch.load(config.checkpoint, map_location="cpu", weights_only=True)
            expected = checkpoint.get("tokenizer_sha256")
            actual = hashlib.sha256(config.tokenizer.read_bytes()).hexdigest()
            add("prism:tokenizer_fingerprint", expected in (None, actual),
                f"checkpoint step {checkpoint.get('step')}, tokenizer sha256 {actual[:12]}... "
                + ("matches" if expected == actual else "NOT verified" if expected is None else "MISMATCH"),
                hard=prism_required)
    except Exception as error:
        add("prism:check", False, f"{type(error).__name__}: {error}", hard=prism_required)

    report = {"ok": not hard_fail, "prism_required": prism_required, "checks": checks}
    if as_json:
        print(json.dumps(report, indent=2))
    else:
        for c in checks:
            if startup and c["ok"]:
                continue
            mark = "OK  " if c["ok"] else ("FAIL" if c["hard"] else "WARN")
            print(f"[{mark}] {c['check']}: {c['detail']}")
        print("environment OK" if not hard_fail else "environment check FAILED (see FAIL lines)")
    return 0 if not hard_fail else 1


if __name__ == "__main__":
    sys.exit(main())

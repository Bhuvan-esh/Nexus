"""Engine 2 -- adapter between NEXUS and the PRISM Kannada masked language model.

PRISM is an independent project (``PRISM_HOME``, default ``../PRISM``). NEXUS
imports it only here, lazily, so

* NEXUS starts and works without PRISM (fallback: PRISM evidence is reported
  as unavailable and fusion re-weights the remaining engines);
* the model is loaded once per process and shared by all requests;
* PRISM never imports NEXUS (no circular dependency).

PRISM only *scores* Kannada candidates that the phonetic engine and STAIR
produced. It never generates candidates.

Configuration (environment variables):

``PRISM_ENABLED``     ``1``/``0`` (default 1)
``PRISM_HOME``        path of the PRISM project (default: sibling ``PRISM``)
``PRISM_CHECKPOINT``  model checkpoint (default ``$PRISM_HOME/artifacts/prism-s-v1/best.pt``)
``PRISM_TOKENIZER``   tokenizer (default ``$PRISM_HOME/artifacts/tokenizer_v2/prism_kn16k.model``)
``PRISM_THREADS``     torch CPU threads for inference (default 4)
``PRISM_PLL_VARIANT`` ``word_l2r`` (default) or ``original``
``PRISM_NORMALIZATION`` ``sum`` (default) or ``mean``
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

logger = logging.getLogger("nexus.prism")
REPO_ROOT = Path(__file__).resolve().parents[4]


def _env_path(name: str, default: Path) -> Path:
    value = os.getenv(name)
    return Path(value).expanduser() if value else default


@dataclass
class PrismConfig:
    enabled: bool = field(default_factory=lambda: os.getenv("PRISM_ENABLED", "1").lower() not in ("0", "false", "no"))
    home: Path = field(default_factory=lambda: _env_path("PRISM_HOME", REPO_ROOT.parent / "PRISM"))
    checkpoint: Path | None = None
    tokenizer: Path | None = None
    threads: int = field(default_factory=lambda: int(os.getenv("PRISM_THREADS", "4")))
    # Chosen on the dev split (docs/PRISM_INTEGRATION.md): summed PLL ranks
    # conventional spellings far better than per-token mean PLL.
    pll_variant: str = field(default_factory=lambda: os.getenv("PRISM_PLL_VARIANT", "word_l2r"))
    normalization: str = field(default_factory=lambda: os.getenv("PRISM_NORMALIZATION", "sum"))
    cache_size: int = 4096

    def __post_init__(self) -> None:
        if self.checkpoint is None:
            self.checkpoint = _env_path("PRISM_CHECKPOINT", self.home / "artifacts" / "prism-s-v1" / "best.pt")
        if self.tokenizer is None:
            self.tokenizer = _env_path("PRISM_TOKENIZER", self.home / "artifacts" / "tokenizer_v2" / "prism_kn16k.model")


@dataclass
class PrismCandidateScore:
    candidate: str
    score: float | None
    rank: int
    valid: bool
    token_count: int
    scoring_method: str
    warnings: list[str]
    metadata: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "candidate": self.candidate,
            "score": None if self.score is None else round(self.score, 4),
            "rank": self.rank,
            "valid": self.valid,
            "token_count": self.token_count,
            "scoring_method": self.scoring_method,
            "warnings": self.warnings,
        }


class PrismAdapter:
    """Thread-safe, lazily loaded PRISM scorer with an LRU result cache."""

    def __init__(self, config: PrismConfig | None = None, scorer: Any | None = None) -> None:
        self.config = config or PrismConfig()
        self._scorer = scorer
        self._lock = threading.Lock()
        # One inference at a time: the model is shared, torch already uses
        # several threads per call, and the LRU cache is not thread-safe.
        self._score_lock = threading.Lock()
        self._load_attempted = scorer is not None
        self._error: str | None = None
        self._cache: OrderedDict[tuple, list[PrismCandidateScore]] = OrderedDict()
        self.load_seconds: float | None = None
        self.module_origin: str | None = None

    # ------------------------------------------------------------------
    def _ensure_loaded(self) -> bool:
        if self._scorer is not None:
            return True
        if not self.config.enabled:
            self._error = "disabled by PRISM_ENABLED=0"
            return False
        with self._lock:
            if self._scorer is not None:
                return True
            if self._load_attempted:
                return False
            self._load_attempted = True
            started = time.perf_counter()
            try:
                if not self.config.checkpoint.is_file():
                    raise FileNotFoundError(f"PRISM checkpoint not found: {self.config.checkpoint}")
                if not self.config.tokenizer.is_file():
                    raise FileNotFoundError(f"PRISM tokenizer not found: {self.config.tokenizer}")
                # Import PRISM from PRISM_HOME explicitly, never from whatever
                # "prism" happens to be importable (e.g. a stale copy).
                source = (self.config.home / "src").resolve()
                if not (source / "prism" / "scoring.py").is_file():
                    raise ImportError(f"PRISM source not found under {source} (set PRISM_HOME)")
                if str(source) not in sys.path:
                    sys.path.insert(0, str(source))
                import prism.scoring

                origin = Path(prism.scoring.__file__).resolve()
                if source not in origin.parents:
                    raise ImportError(f"'prism' resolved to {origin}, not to PRISM_HOME {source}")
                self.module_origin = str(origin)
                PrismScorer = prism.scoring.PrismScorer
                import torch

                torch.set_num_threads(max(1, self.config.threads))
                self._scorer = PrismScorer(self.config.checkpoint, self.config.tokenizer, device="cpu")
                self.load_seconds = round(time.perf_counter() - started, 2)
                logger.info("PRISM loaded from %s in %.2fs", self.config.checkpoint, self.load_seconds)
                return True
            except Exception as error:  # any failure means fallback, never a crash
                self._error = f"{type(error).__name__}: {error}"
                logger.warning("PRISM unavailable, continuing without contextual scoring: %s", self._error)
                return False

    @property
    def available(self) -> bool:
        return self._ensure_loaded()

    def status(self) -> dict[str, Any]:
        available = self._ensure_loaded()
        status: dict[str, Any] = {
            "available": available,
            "enabled": self.config.enabled,
            "prism_home": str(self.config.home),
            "checkpoint": str(self.config.checkpoint),
            "tokenizer": str(self.config.tokenizer),
            "scoring_method": f"masked_pll[{self.config.pll_variant}]/{self.config.normalization}",
        }
        if available:
            status["model"] = self._scorer.identity.as_dict()
            status["load_seconds"] = self.load_seconds
            status["module"] = self.module_origin
        else:
            status["reason"] = self._error
        return status

    # ------------------------------------------------------------------
    def score(
        self,
        candidates: Sequence[str],
        left_context: str = "",
        right_context: str = "",
        metadata: Sequence[dict[str, Any]] | None = None,
    ) -> list[PrismCandidateScore] | None:
        """Score Kannada candidates in context. Returns ``None`` when PRISM is unavailable.

        Results preserve each candidate's metadata and are ranked best-first.
        Invalid candidates are kept with ``valid=False`` and a warning.
        """
        if not candidates:
            return []
        if not self._ensure_loaded():
            return None
        key = (tuple(candidates), left_context, right_context)
        with self._score_lock:
            return self._score_locked(key, candidates, left_context, right_context, metadata)

    def _score_locked(self, key, candidates, left_context, right_context, metadata):
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return self._attach(cached, candidates, metadata)
        try:
            ranked = self._scorer.score_candidates(
                left_context=left_context,
                right_context=right_context,
                candidates=list(candidates),
                pll_variant=self.config.pll_variant,
                normalization=self.config.normalization,
            )
        except Exception as error:
            logger.warning("PRISM scoring failed, falling back: %s", error)
            return None
        results: list[PrismCandidateScore] = []
        for item in ranked:
            results.append(
                PrismCandidateScore(
                    candidate=str(item["candidate"]),
                    score=item.get("score"),
                    rank=int(item["rank"]),
                    valid=bool(item["valid"]),
                    token_count=int(item.get("token_count", 0)),
                    scoring_method=str(item["scoring_method"]),
                    warnings=list(item.get("warnings", [])),
                    metadata={"input_index": item.get("input_index"), "duplicates": item.get("duplicate_input_indices", [])},
                )
            )
        self._cache[key] = results
        if len(self._cache) > self.config.cache_size:
            self._cache.popitem(last=False)
        return self._attach(results, candidates, metadata)

    @staticmethod
    def _attach(
        results: list[PrismCandidateScore],
        candidates: Sequence[str],
        metadata: Sequence[dict[str, Any]] | None,
    ) -> list[PrismCandidateScore]:
        if metadata is None:
            return results
        attached = []
        for result in results:
            index = result.metadata.get("input_index")
            extra = dict(metadata[index]) if index is not None and index < len(metadata) else {}
            attached.append(
                PrismCandidateScore(**{**result.__dict__, "metadata": {**result.metadata, **extra}})
            )
        return attached


_default_adapter: PrismAdapter | None = None
_default_lock = threading.Lock()


def get_prism_adapter() -> PrismAdapter:
    """Process-wide shared adapter (the model is loaded at most once)."""
    global _default_adapter
    if _default_adapter is None:
        with _default_lock:
            if _default_adapter is None:
                _default_adapter = PrismAdapter()
    return _default_adapter

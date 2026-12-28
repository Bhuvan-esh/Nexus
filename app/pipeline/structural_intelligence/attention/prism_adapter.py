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
``PRISM_REQUIRED``    ``1`` makes readiness fail (HTTP 503 on ``/health/ready``)
                      when PRISM cannot be loaded, instead of silently serving
                      the phonetic + STAIR fallback (default 0)
"""

from __future__ import annotations

import hashlib
import inspect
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
    required: bool = field(default_factory=lambda: os.getenv("PRISM_REQUIRED", "0").lower() in ("1", "true", "yes"))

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
        self.checkpoint_sha256: str | None = None
        self._last_runtime_error: str | None = None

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
                self._scorer = self._load_scorer()
                self.load_seconds = round(time.perf_counter() - started, 2)
                _record_load(self.load_seconds, None)
                logger.info("PRISM loaded (%s) in %.2fs", self.config.checkpoint.name, self.load_seconds)
                return True
            except Exception as error:  # any failure means fallback, never a crash
                self._error = f"{type(error).__name__}: {error}"
                _record_load(None, type(error).__name__)
                logger.warning("PRISM unavailable, continuing without contextual scoring: %s", self._error)
                return False

    def _load_scorer(self) -> Any:
        """Import PRISM from PRISM_HOME and load the checkpoint (called once, under the load lock)."""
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
        scorer = PrismScorer(self.config.checkpoint, self.config.tokenizer, device="cpu")
        digest = hashlib.sha256()
        with open(self.config.checkpoint, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        self.checkpoint_sha256 = digest.hexdigest()
        return scorer

    @property
    def available(self) -> bool:
        return self._ensure_loaded()

    @property
    def loaded(self) -> bool:
        """True once the model is in memory (never triggers loading)."""
        return self._scorer is not None

    @property
    def load_attempted(self) -> bool:
        return self._load_attempted or self._scorer is not None

    def fingerprint(self) -> str:
        """Identity of the scoring model for cache keys (does not load the model)."""
        if self._scorer is None:
            if self._load_attempted or not self.config.enabled:
                return "prism-unavailable"
            return "prism-not-loaded"
        identity = getattr(self._scorer, "identity", None)
        tokenizer = getattr(identity, "tokenizer_sha256", "?") if identity is not None else "?"
        return f"prism:{self.checkpoint_sha256 or 'injected'}:{tokenizer}:{self.config.pll_variant}/{self.config.normalization}"

    def public_status(self) -> dict[str, Any]:
        """Status safe for public API responses: no filesystem paths, no exception text."""
        status: dict[str, Any] = {
            "available": self.loaded,
            "load_attempted": self.load_attempted,
            "enabled": self.config.enabled,
            "required": self.config.required,
            "checkpoint": self.config.checkpoint.name,
            "tokenizer": self.config.tokenizer.name,
            "scoring_method": f"masked_pll[{self.config.pll_variant}]/{self.config.normalization}",
            "threads": self.config.threads,
        }
        if self.loaded:
            identity = getattr(self._scorer, "identity", None)
            info = identity.as_dict() if identity is not None and hasattr(identity, "as_dict") else {}
            status.update({key: info.get(key) for key in ("checkpoint_step", "parameters", "tokenizer_sha256",
                                                          "trained_sequence_length")})
            status["checkpoint_sha256"] = self.checkpoint_sha256
            status["load_seconds"] = self.load_seconds
        elif self.load_attempted:
            status["reason"] = (self._error or "unavailable").split(":")[0]  # exception class only
        return status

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
            identity = getattr(self._scorer, "identity", None)
            status["model"] = identity.as_dict() if identity is not None and hasattr(identity, "as_dict") else {}
            status["load_seconds"] = self.load_seconds
            status["module"] = self.module_origin
        else:
            status["reason"] = self._error or self._last_runtime_error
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
            _record_inference(cache_hit=True)
            return self._attach(cached, candidates, metadata)
        started = time.perf_counter()
        try:
            params = inspect.signature(self._scorer.score_candidates).parameters
            if "left_context" in params:
                ranked = self._scorer.score_candidates(
                    left_context=left_context,
                    right_context=right_context,
                    candidates=list(candidates),
                    pll_variant=self.config.pll_variant,
                    normalization=self.config.normalization,
                )
            else:
                ranked = self._scorer.score_candidates(
                    context=left_context,
                    candidates=list(candidates),
                )
        except Exception as error:
            self._last_runtime_error = f"scoring failed: {type(error).__name__}"
            _record_inference(failed=True)
            logger.warning("PRISM scoring failed, falling back: %s", type(error).__name__)
            return None
        _record_inference(seconds=time.perf_counter() - started)
        first_index: dict[str, int] = {}
        for idx, cand in enumerate(candidates):
            first_index.setdefault(cand, idx)
        results: list[PrismCandidateScore] = []
        for item in ranked:
            cand_str = str(item["candidate"])
            score_val = item.get("score")
            if score_val is None:
                score_val = item.get("raw_score") if self.config.normalization == "sum" else item.get("normalized_score")
            token_count = item.get("token_count")
            if token_count is None:
                token_count = max(0, int(item.get("candidate_token_end", 0)) - int(item.get("candidate_token_start", 0)))
            input_idx = item.get("input_index")
            if input_idx is None:
                input_idx = first_index.get(cand_str)
            results.append(
                PrismCandidateScore(
                    candidate=cand_str,
                    score=score_val,
                    rank=int(item["rank"]),
                    valid=bool(item.get("valid", True)),
                    token_count=int(token_count),
                    scoring_method=str(item["scoring_method"]),
                    warnings=list(item.get("warnings", [])),
                    metadata={"input_index": input_idx, "duplicates": item.get("duplicate_input_indices", [])},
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


def _record_load(seconds: float | None, error: str | None) -> None:
    try:
        from app.core.metrics import metrics

        metrics.record_model_load(seconds, error)
    except Exception:  # metrics must never affect scoring
        pass


def _record_inference(seconds: float | None = None, cache_hit: bool = False, failed: bool = False) -> None:
    try:
        from app.core.metrics import metrics

        metrics.record_prism(seconds=seconds, cache_hit=cache_hit, failed=failed)
    except Exception:
        pass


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

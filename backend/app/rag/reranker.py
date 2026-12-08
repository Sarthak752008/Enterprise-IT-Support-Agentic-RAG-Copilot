"""Optional lazy-loaded CrossEncoder reranker with safe RRF fallback."""

from dataclasses import dataclass
from functools import lru_cache

from app.core.config import get_settings
from app.rag.fusion import FusedCandidate


@dataclass
class RerankOutput:
    """Reranked candidates plus explicit trace flags."""

    candidates: list[FusedCandidate]
    reranker_used: bool
    fallback_reason: str | None = None


class CrossEncoderReranker:
    """Lazy-loaded CrossEncoder reranker; degrades cleanly to RRF order if disabled/unavailable."""

    def __init__(self, model_name: str | None = None, enabled: bool | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.cross_encoder_model
        self.enabled = settings.enable_cross_encoder if enabled is None else enabled
        self._model: object | None = None
        self._load_error: str | None = None

    def _get_model(self) -> object | None:
        if not self.enabled:
            return None
        if self._model is not None:
            return self._model
        if self._load_error is not None:
            return None
        try:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name, device="cpu")
            return self._model
        except Exception as exc:
            self._load_error = str(exc)
            return None

    def rerank(
        self, *, query: str, candidates: list[FusedCandidate], top_k: int = 3
    ) -> RerankOutput:
        if not candidates:
            return RerankOutput(candidates=[], reranker_used=False)

        if not self.enabled:
            return RerankOutput(
                candidates=candidates[:top_k],
                reranker_used=False,
                fallback_reason="CrossEncoder disabled by configuration",
            )

        model = self._get_model()
        if model is None:
            return RerankOutput(
                candidates=candidates[:top_k],
                reranker_used=False,
                fallback_reason=f"CrossEncoder unavailable: {self._load_error or 'load failed'}",
            )

        pairs = [(query, c.content) for c in candidates]
        scores = model.predict(pairs)  # type: ignore[attr-defined]
        scored = sorted(
            zip(candidates, scores),
            key=lambda pair: float(pair[1]),
            reverse=True,
        )
        return RerankOutput(
            candidates=[item for item, _ in scored[:top_k]],
            reranker_used=True,
        )


@lru_cache
def get_default_reranker() -> CrossEncoderReranker:
    """Return process-wide cached CrossEncoderReranker so weights load once."""
    return CrossEncoderReranker()

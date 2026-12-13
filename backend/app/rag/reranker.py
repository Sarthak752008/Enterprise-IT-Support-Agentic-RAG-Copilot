"""Optional lazy-loaded CrossEncoder reranker with safe RRF fallback."""

from dataclasses import dataclass
from functools import lru_cache
import re
from threading import Lock, Thread

from app.core.config import get_settings
from app.rag.embeddings import transformer_load_lock
from app.rag.fusion import FusedCandidate

_COORDINATED_REQUEST = re.compile(
    r"\s+and\s+(?=(?:(?:i|we)\s+)?(?:need to|want to|have to|cannot|can't|how do|how can|what should)\b)",
    re.I,
)
_QUANTIZED_MINILM = "Xenova/ms-marco-MiniLM-L-6-v2-quantized"


def load_fastembed_cross_encoder(model_name: str):
    """Load an ONNX reranker with limited CPU memory retention."""
    from fastembed.common.model_description import ModelSource
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    if model_name == _QUANTIZED_MINILM and not any(
        entry["model"] == model_name for entry in TextCrossEncoder.list_supported_models()
    ):
        TextCrossEncoder.add_custom_model(
            model=model_name,
            sources=ModelSource(hf="Xenova/ms-marco-MiniLM-L-6-v2"),
            model_file="onnx/model_quantized.onnx",
            license="apache-2.0",
        )
    return TextCrossEncoder(model_name=model_name, threads=1, enable_cpu_mem_arena=False)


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
        self._backend = settings.cross_encoder_backend
        self.enabled = settings.enable_cross_encoder if enabled is None else enabled
        self._model: object | None = None
        self._load_error: str | None = None
        self._load_started = False
        self._load_lock = Lock()

    def start_warmup(self) -> None:
        """Start loading the optional model once, outside the request path."""
        with self._load_lock:
            if not self.enabled or self._load_started:
                return
            Thread(target=self._load_model, name="cross-encoder-warmup", daemon=True).start()
            self._load_started = True

    def _load_model(self) -> None:
        try:
            with transformer_load_lock:
                if self._backend == "fastembed":
                    self._model = load_fastembed_cross_encoder(self.model_name)
                else:
                    from sentence_transformers import CrossEncoder

                    self._model = CrossEncoder(self.model_name, device="cpu")
        except Exception as exc:
            self._load_error = str(exc)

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

        model = self._model
        if model is None:
            self.start_warmup()
            return RerankOutput(
                candidates=candidates[:top_k],
                reranker_used=False,
                fallback_reason=(
                    f"CrossEncoder unavailable: {self._load_error}"
                    if self._load_error
                    else "CrossEncoder is warming up"
                ),
            )

        clauses = _COORDINATED_REQUEST.split(query, maxsplit=1)
        queries = [query]
        if top_k > 1 and len(clauses) == 2 and all(len(clause.split()) >= 3 for clause in clauses):
            queries.extend(clauses)
        passages = [f"{c.document_title}\n{c.section_title}\n{c.content}" for c in candidates]
        pairs = [(search_query, passage) for search_query in queries for passage in passages]
        if self._backend == "fastembed":
            scores = list(model.rerank_pairs(pairs, batch_size=2))  # type: ignore[attr-defined]
        else:
            scores = model.predict(pairs)  # type: ignore[attr-defined]
        num_candidates = len(candidates)
        scored = sorted(
            zip(candidates, scores[:num_candidates]),
            key=lambda pair: float(pair[1]),
            reverse=True,
        )
        selected: dict[str, FusedCandidate] = {}
        for position in range(1, len(queries)):
            offset = position * num_candidates
            best = max(range(num_candidates), key=lambda index: float(scores[offset + index]))
            candidate = candidates[best]
            selected.setdefault(candidate.chunk_id, candidate)
        for candidate, _ in scored:
            selected.setdefault(candidate.chunk_id, candidate)
        return RerankOutput(
            candidates=list(selected.values())[:top_k],
            reranker_used=True,
        )


@lru_cache
def get_default_reranker() -> CrossEncoderReranker:
    """Return process-wide cached CrossEncoderReranker so weights load once."""
    return CrossEncoderReranker()

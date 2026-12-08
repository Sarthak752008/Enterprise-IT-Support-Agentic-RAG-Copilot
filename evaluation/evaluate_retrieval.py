"""Reproducible retrieval evaluation script for BM25, Dense, and Hybrid (RRF) search."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys

# Ensure backend package is importable when invoked from repo root
REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.rag.embeddings import (  # noqa: E402
    DeterministicHashEmbeddingProvider,
    SentenceTransformerEmbeddingProvider,
)
from app.rag.reranker import CrossEncoderReranker  # noqa: E402
from app.rag.retriever import HybridRetriever  # noqa: E402
from app.rag.vectorstore import build_vector_store  # noqa: E402


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 2)


def evaluate_mode(
    *,
    retriever: HybridRetriever,
    questions: list[dict[str, object]],
    organization_id: str,
    mode: str,
    top_k: int,
) -> dict[str, object]:
    in_scope = [q for q in questions if q.get("in_scope")]
    latencies: list[float] = []
    recall_scores: list[float] = []
    precision_scores: list[float] = []
    hit_at_1 = 0
    hit_at_3 = 0
    hit_at_5 = 0
    mrr_scores: list[float] = []

    with SessionLocal() as db:
        for item in in_scope:
            expected = set(item["expected_doc_titles"])  # type: ignore[arg-type]
            res = retriever.retrieve(
                db=db,
                question=str(item["question"]),
                organization_id=organization_id,
                user_role="employee",
                top_k=top_k,
                mode=mode,
            )
            latencies.append(float(res.timings_ms.get("total_ms", 0.0)))
            retrieved_titles = [c.document_title for c in res.chunks]

            if any(t in expected for t in retrieved_titles[:1]):
                hit_at_1 += 1
            if any(t in expected for t in retrieved_titles[:3]):
                hit_at_3 += 1
            if any(t in expected for t in retrieved_titles[:5]):
                hit_at_5 += 1

            matched_docs = {t for t in retrieved_titles[:top_k] if t in expected}
            recall_scores.append(len(matched_docs) / len(expected) if expected else 0.0)
            precision_scores.append(
                sum(1 for t in retrieved_titles[:top_k] if t in expected) / max(1, len(retrieved_titles[:top_k]))
            )

            rr = 0.0
            for rank, title in enumerate(retrieved_titles, start=1):
                if title in expected:
                    rr = 1.0 / rank
                    break
            mrr_scores.append(rr)

    n = max(1, len(in_scope))
    return {
        "mode": mode,
        "in_scope_queries": len(in_scope),
        "recall_at_k": round(sum(recall_scores) / n, 4),
        "precision_at_k": round(sum(precision_scores) / n, 4),
        "hit_at_1": round(hit_at_1 / n, 4),
        "hit_at_3": round(hit_at_3 / n, 4),
        "hit_at_5": round(hit_at_5 / n, 4),
        "mrr": round(sum(mrr_scores) / n, 4),
        "median_latency_ms": round(statistics.median(latencies), 2) if latencies else 0.0,
        "p95_latency_ms": _percentile(latencies, 95),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate BM25, Dense, and Hybrid retrieval.")
    parser.add_argument(
        "--dataset",
        default=str(REPO_ROOT / "evaluation" / "questions.jsonl"),
        help="Path to labelled questions.jsonl",
    )
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--offline-hash-embedder",
        action="store_true",
        help="Use deterministic hash embedder instead of downloading SentenceTransformers",
    )
    parser.add_argument("--no-reranker", action="store_true", help="Disable CrossEncoder reranking")
    args = parser.parse_args()

    questions = [
        json.loads(line)
        for line in Path(args.dataset).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    with SessionLocal() as db:
        org = db.query(Organization).filter(Organization.slug == "acme-demo-corp").first()
        if org is None:
            print("Error: 'acme-demo-corp' organization not found. Seed demo users & docs first.", file=sys.stderr)
            return 1
        org_id = org.id

    settings = get_settings()
    embedder = (
        DeterministicHashEmbeddingProvider()
        if args.offline_hash_embedder
        else SentenceTransformerEmbeddingProvider()
    )
    reranker = CrossEncoderReranker(enabled=not args.no_reranker)
    retriever = HybridRetriever(
        embedder=embedder,
        vector_store=build_vector_store(),
        reranker=reranker,
    )

    results = {}
    for mode in ("bm25", "dense", "hybrid"):
        results[mode] = evaluate_mode(
            retriever=retriever,
            questions=questions,
            organization_id=org_id,
            mode=mode,
            top_k=args.top_k,
        )

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "dataset": str(Path(args.dataset).name),
        "total_questions": len(questions),
        "top_k": args.top_k,
        "embedding_model": "deterministic-hash" if args.offline_hash_embedder else settings.embedding_model,
        "cross_encoder_enabled": not args.no_reranker,
        "vector_store_backend": settings.vector_store_backend,
        "metrics": results,
    }

    out_dir = REPO_ROOT / "evaluation" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"retrieval_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nSaved evaluation report to {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

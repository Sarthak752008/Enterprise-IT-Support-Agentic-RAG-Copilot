"""In-memory TTL response cache for verified, policy-compliant IT answers."""

from dataclasses import dataclass
import threading
import time
from typing import Any


@dataclass
class CachedResponse:
    """Cached grounded copilot response payload."""

    content: str
    source_used: str
    citations: list[dict[str, Any]]
    verification_status: str
    verification_reasons: list[str]
    issue_category: str | None
    suggested_priority: str | None
    model_name: str
    expires_at: float


class ResponseCache:
    """Thread-safe TTL cache keyed by (organization_id, normalized_query, kb_fingerprint)."""

    def __init__(self, ttl_seconds: int = 300, max_entries: int = 256) -> None:
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._store: dict[str, CachedResponse] = {}
        self.hits = 0
        self.misses = 0

    @staticmethod
    def make_key(organization_id: str, query: str, kb_fingerprint: str) -> str:
        norm = " ".join(query.lower().strip().split())
        return f"{organization_id}::{kb_fingerprint}::{norm}"

    def get(self, organization_id: str, query: str, kb_fingerprint: str) -> CachedResponse | None:
        key = self.make_key(organization_id, query, kb_fingerprint)
        now = time.monotonic()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                self.misses += 1
                return None
            if item.expires_at < now:
                del self._store[key]
                self.misses += 1
                return None
            self.hits += 1
            return item

    def set(
        self,
        organization_id: str,
        query: str,
        kb_fingerprint: str,
        value: CachedResponse,
    ) -> None:
        key = self.make_key(organization_id, query, kb_fingerprint)
        with self._lock:
            if len(self._store) >= self._max_entries:
                oldest = min(self._store.items(), key=lambda kv: kv[1].expires_at)[0]
                del self._store[oldest]
            value.expires_at = time.monotonic() + self._ttl
            self._store[key] = value

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self.hits + self.misses
            hit_rate = round((self.hits / total) * 100, 1) if total > 0 else 0.0
            return {
                "entries": len(self._store),
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate_pct": hit_rate,
            }


shared_response_cache = ResponseCache()

"""Tavily public web search client with strict PII/private-context sanitization."""

from dataclasses import dataclass
import re

import httpx

from app.core.config import get_settings


@dataclass
class WebSearchResult:
    """Normalized public web search hit."""

    title: str
    url: str
    snippet: str
    published_date: str | None = None


def sanitize_public_query(query: str) -> str:
    """
    Strip emails, IPv4 addresses, internal hostnames, and token-like strings
    before sending any eligible query to a public search provider.
    """
    cleaned = re.sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[redacted-email]", query)
    cleaned = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "[redacted-ip]", cleaned)
    cleaned = re.sub(r"\b[a-zA-Z0-9-]+\.(?:local|internal|corp|lan)\b", "[internal-host]", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(?:sk-|tvly-|gsk_|Bearer\s+)[A-Za-z0-9_-]{8,}\b", "[redacted-token]", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


class TavilySearchClient:
    """Config-gated Tavily Search API client (disabled unless TAVILY_API_KEY is set)."""

    def __init__(self, api_key: str | None = None, timeout_seconds: int = 15) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.tavily_api_key
        self._timeout = timeout_seconds

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key.strip())

    def search(self, query: str, max_results: int = 4) -> list[WebSearchResult]:
        if not self.is_configured:
            return []

        safe_query = sanitize_public_query(query)
        if not safe_query:
            return []

        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": self._api_key,
                    "query": safe_query,
                    "search_depth": "basic",
                    "max_results": max_results,
                    "include_answer": False,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        results: list[WebSearchResult] = []
        for item in data.get("results") or []:
            url = str(item.get("url", "")).strip()
            if not url:
                continue
            results.append(
                WebSearchResult(
                    title=str(item.get("title", "External Source")).strip(),
                    url=url,
                    snippet=str(item.get("content", "")).strip()[:600],
                    published_date=item.get("published_date"),
                )
            )
        return results

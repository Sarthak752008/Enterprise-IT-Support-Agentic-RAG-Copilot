"""Configurable LLM provider abstraction (Groq-compatible OpenAI chat completions)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
from typing import Any

import httpx

from app.core.config import get_settings


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider call fails or times out."""


@dataclass
class LLMResult:
    """Typed LLM response with optional token usage metadata."""

    text: str
    model_name: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMProvider(ABC):
    """Interface for chat completion providers."""

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if provider credentials are configured."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return configured model identifier."""

    @abstractmethod
    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult:
        """Execute a chat completion request."""

    def complete_json(
        self, *, system_prompt: str, user_prompt: str
    ) -> tuple[dict[str, Any], LLMResult]:
        """Execute a JSON-formatted completion and parse the returned object."""
        res = self.complete(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.0,
            json_mode=True,
        )
        raw = res.text.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.startswith("json"):
                raw = raw[4:].strip()
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("Expected JSON object")
            return parsed, res
        except Exception as exc:
            raise LLMProviderError(f"Invalid JSON from LLM provider: {exc}") from exc


class GroqCompatibleLLMProvider(LLMProvider):
    """Groq / OpenAI-compatible HTTP chat completions provider."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.groq_api_key
        self._base_url = (base_url or settings.llm_base_url).rstrip("/")
        self._model = model or settings.llm_model
        self._timeout = timeout_seconds or settings.llm_timeout_seconds

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key.strip())

    @property
    def model_name(self) -> str:
        return self._model

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult:
        if not self.is_configured:
            raise LLMProviderError("LLM provider is not configured (GROQ_API_KEY is missing).")

        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(
                    f"{self._base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise LLMProviderError("LLM provider request timed out.") from exc
        except httpx.HTTPStatusError as exc:
            raise LLMProviderError(
                f"LLM provider returned HTTP {exc.response.status_code}."
            ) from exc
        except Exception as exc:
            raise LLMProviderError(f"LLM provider request failed: {exc}") from exc

        choices = data.get("choices") or []
        if not choices:
            raise LLMProviderError("LLM provider returned empty choices.")
        content = str(choices[0].get("message", {}).get("content", ""))
        usage = data.get("usage") or {}
        return LLMResult(
            text=content,
            model_name=str(data.get("model", self._model)),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )

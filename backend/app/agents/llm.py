"""Configurable LLM provider abstraction (Groq-compatible OpenAI chat completions)."""

from abc import ABC, abstractmethod
import base64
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
    """Interface for chat completion and multimodal providers."""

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

    def analyze_image(
        self,
        *,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
    ) -> LLMResult:
        """Analyze an image with a multimodal vision model."""
        raise LLMProviderError("Multimodal image analysis is not supported by this provider.")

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
        self._fallback_model = settings.groq_fallback_model.strip()
        self._max_completion_tokens = settings.groq_max_completion_tokens
        self.vision_model = settings.groq_vision_model.strip()
        self._timeout = timeout_seconds or settings.llm_timeout_seconds

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key.strip())

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def vision_configured(self) -> bool:
        return self.is_configured and bool(self.vision_model)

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
        return self._send_completion(payload, fallback_model=self._fallback_model)

    def analyze_image(
        self, *, image_bytes: bytes, mime_type: str, prompt: str,
    ) -> LLMResult:
        if not self.vision_configured:
            raise LLMProviderError("Groq vision is not configured.")

        image_data = base64.b64encode(image_bytes).decode("ascii")
        return self._send_completion({
            "model": self.vision_model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{image_data}"}},
                ],
            }],
            "temperature": 0.0,
        })

    def _send_completion(self, payload: dict[str, Any], *, fallback_model: str = "") -> LLMResult:
        if self._max_completion_tokens > 0:
            payload["max_completion_tokens"] = self._max_completion_tokens

        endpoint = f"{self._base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(endpoint, headers=headers, json=payload)
                if resp.status_code == 429 and fallback_model and fallback_model != payload["model"]:
                    payload["model"] = fallback_model
                    resp = client.post(endpoint, headers=headers, json=payload)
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
            model_name=str(data.get("model", payload["model"])),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )


class GeminiLLMProvider(LLMProvider):
    """Google Gemini REST API provider supporting text and multimodal vision."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.gemini_api_key
        self._model = model or settings.gemini_model
        self._timeout = timeout_seconds or settings.llm_timeout_seconds

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key.strip())

    @property
    def model_name(self) -> str:
        return f"gemini/{self._model}"

    def _post_generate(self, payload: dict[str, Any]) -> LLMResult:
        if not self.is_configured:
            raise LLMProviderError("Gemini provider is not configured (GEMINI_API_KEY is missing).")
        fallback_models = [self._model, "gemini-3-flash-preview", "gemini-flash-latest"]
        models_to_try = list(dict.fromkeys(m for m in fallback_models if m))
        last_error: LLMProviderError | None = None
        for model_id in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent"
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    resp = client.post(url, params={"key": self._api_key}, json=payload)
                    if resp.status_code in {404, 429}:
                        last_error = LLMProviderError(f"Gemini model {model_id} returned HTTP {resp.status_code}.")
                        continue
                    resp.raise_for_status()
                    data = resp.json()
            except httpx.TimeoutException:
                last_error = LLMProviderError("Gemini provider request timed out.")
                continue
            except httpx.HTTPStatusError as exc:
                raise LLMProviderError(f"Gemini provider returned HTTP {exc.response.status_code}.") from exc
            except Exception as exc:
                raise LLMProviderError(f"Gemini provider request failed: {exc}") from exc

            candidates = data.get("candidates") or []
            if not candidates:
                last_error = LLMProviderError("Gemini provider returned no candidates.")
                continue
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(str(p.get("text", "")) for p in parts if "text" in p).strip()
            if not text:
                last_error = LLMProviderError("Gemini provider returned empty text.")
                continue
            usage = data.get("usageMetadata") or {}
            return LLMResult(
                text=text,
                model_name=f"gemini/{model_id}",
                prompt_tokens=usage.get("promptTokenCount"),
                completion_tokens=usage.get("candidatesTokenCount"),
            )
        raise last_error or LLMProviderError("All Gemini fallback models failed.")

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult:
        gen_cfg: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": gen_cfg,
        }
        return self._post_generate(payload)

    def analyze_image(
        self,
        *,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
    ) -> LLMResult:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        payload: dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": mime_type, "data": b64}},
                    ],
                }
            ],
            "generationConfig": {"temperature": 0.1},
        }
        return self._post_generate(payload)


_OLLAMA_TAGS_CACHE: tuple[float, list[str]] = (0.0, [])


class OllamaLLMProvider(LLMProvider):
    """Local Ollama provider for private offline text & vision inference."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        model: str | None = None,
        vision_model: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        settings = get_settings()
        self._base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self._root_url = self._base_url[:-3] if self._base_url.endswith("/v1") else self._base_url
        self._model = model or settings.ollama_model
        self._vision_model = vision_model or settings.ollama_vision_model
        self._timeout = max(timeout_seconds or settings.llm_timeout_seconds, 45)

    def list_local_models(self) -> list[str]:
        global _OLLAMA_TAGS_CACHE
        if not self._base_url:
            return []
        import time as _time

        now = _time.monotonic()
        cached_at, cached_models = _OLLAMA_TAGS_CACHE
        if now - cached_at < 30.0:
            return cached_models
        try:
            with httpx.Client(timeout=1.0) as client:
                resp = client.get(f"{self._root_url}/api/tags")
                if resp.status_code != 200:
                    _OLLAMA_TAGS_CACHE = (now, [])
                    return []
                models = [str(m.get("name", "")) for m in resp.json().get("models", []) if m.get("name")]
                _OLLAMA_TAGS_CACHE = (now, models)
                return models
        except Exception:
            _OLLAMA_TAGS_CACHE = (now, [])
            return []

    @property
    def is_configured(self) -> bool:
        models = self.list_local_models()
        if not models:
            return False
        base_target = self._model.split(":")[0]
        return any(m == self._model or m.startswith(f"{base_target}:") or m == base_target for m in models)

    @property
    def model_name(self) -> str:
        return f"ollama/{self._model}"

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult:
        if not self.is_configured:
            raise LLMProviderError(f"Local Ollama model '{self._model}' is not running or not pulled.")
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
        }
        if json_mode:
            payload["format"] = "json"
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(f"{self._base_url}/chat/completions", json=payload)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            raise LLMProviderError(f"Ollama request failed: {exc}") from exc

        choices = data.get("choices") or []
        if not choices:
            raise LLMProviderError("Ollama returned empty choices.")
        content = str(choices[0].get("message", {}).get("content", ""))
        usage = data.get("usage") or {}
        return LLMResult(
            text=content,
            model_name=f"ollama/{self._model}",
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )

    def analyze_image(
        self,
        *,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
    ) -> LLMResult:
        models = self.list_local_models()
        base_vision = self._vision_model.split(":")[0]
        if not any(m == self._vision_model or m.startswith(f"{base_vision}:") for m in models):
            raise LLMProviderError(f"Local Ollama vision model '{self._vision_model}' is not pulled.")
        b64 = base64.b64encode(image_bytes).decode("ascii")
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(
                    f"{self._root_url}/api/chat",
                    json={
                        "model": self._vision_model,
                        "stream": False,
                        "messages": [{"role": "user", "content": prompt, "images": [b64]}],
                    },
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            raise LLMProviderError(f"Ollama vision request failed: {exc}") from exc
        text = str(data.get("message", {}).get("content", "")).strip()
        if not text:
            raise LLMProviderError("Ollama vision returned empty text.")
        return LLMResult(text=text, model_name=f"ollama/{self._vision_model}")


def classify_query_complexity(text: str) -> str:
    """Classify query as 'simple' (short/greeting/FAQ) or 'complex' (multi-step/policy/code)."""
    q = text.strip().lower()
    words = q.split()
    complex_markers = (
        "err_",
        "error",
        "policy",
        "outage",
        "compare",
        "troubleshoot",
        "configure",
        "vpn",
        "mfa",
        "sso",
        "certificate",
        "reimbursement",
        "diagnose",
        "screenshot",
    )
    if len(words) <= 6 and not any(m in q for m in complex_markers):
        return "simple"
    return "complex"


class MultiModelLLMProvider(LLMProvider):
    """Multi-model router across Groq (fast cloud), Gemini (multimodal), and Ollama (local)."""

    def __init__(self, *, routing_mode: str | None = None) -> None:
        settings = get_settings()
        self.groq = GroqCompatibleLLMProvider()
        self.gemini = GeminiLLMProvider()
        self.ollama = OllamaLLMProvider()
        self.routing_mode = (routing_mode or settings.llm_routing_mode or "auto").lower()

    def _ordered_providers(self, complexity: str = "complex") -> list[LLMProvider]:
        if self.routing_mode == "gemini":
            return [self.gemini, self.groq, self.ollama]
        if self.routing_mode == "ollama":
            return [self.ollama, self.groq, self.gemini]
        # Auto mode: fast cloud first (Groq -> Gemini), local Ollama as resilient fallback
        return [self.groq, self.gemini, self.ollama]

    @property
    def is_configured(self) -> bool:
        return self.groq.is_configured or self.gemini.is_configured or self.ollama.is_configured

    @property
    def model_name(self) -> str:
        for provider in self._ordered_providers("complex"):
            if provider.is_configured:
                return provider.model_name
        return self.groq.model_name

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult:
        complexity = classify_query_complexity(user_prompt)
        last_error: Exception | None = None
        for provider in self._ordered_providers(complexity):
            if not provider.is_configured:
                continue
            try:
                return provider.complete(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    json_mode=json_mode,
                )
            except LLMProviderError as exc:
                last_error = exc
                continue
        if last_error is not None:
            raise last_error
        raise LLMProviderError("No LLM provider is configured (Groq, Gemini, or local Ollama).")

    def analyze_image(
        self,
        *,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
    ) -> LLMResult:
        last_error: Exception | None = None
        vision_order: list[LLMProvider] = (
            [self.ollama, self.gemini] if self.routing_mode == "ollama" else [self.gemini, self.ollama]
        )
        if self.groq.vision_configured:
            if self.routing_mode in {"groq", "auto"}:
                vision_order.insert(0, self.groq)
            else:
                vision_order.append(self.groq)
        for provider in vision_order:
            try:
                return provider.analyze_image(
                    image_bytes=image_bytes,
                    mime_type=mime_type,
                    prompt=prompt,
                )
            except LLMProviderError as exc:
                last_error = exc
                continue
        if last_error is not None:
            raise last_error
        raise LLMProviderError("No multimodal vision provider is configured (Gemini or local Ollama vision).")


def get_multimodel_status() -> dict[str, Any]:
    """Return live status of Groq, Gemini, and Local Ollama providers."""
    settings = get_settings()
    groq = GroqCompatibleLLMProvider()
    gemini = GeminiLLMProvider()
    ollama = OllamaLLMProvider()
    local_models = ollama.list_local_models()
    return {
        "routing_mode": settings.llm_routing_mode,
        "groq": {
            "status": "configured" if groq.is_configured else "not_configured",
            "model": settings.llm_model,
            "vision_model": groq.vision_model if groq.vision_configured else None,
        },
        "gemini": {
            "status": "configured" if gemini.is_configured else "not_configured",
            "model": settings.gemini_model,
        },
        "ollama": {
            "status": "connected" if ollama.is_configured else ("online_no_model" if local_models else "offline"),
            "model": settings.ollama_model,
            "vision_model": settings.ollama_vision_model,
            "available_models": local_models,
        },
    }

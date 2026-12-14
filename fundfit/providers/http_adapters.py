"""HTTP adapters: OpenAI-compatible (Groq, OpenRouter) and Gemini REST."""

from __future__ import annotations

import json

import httpx

from .base import Provider, RawReply
from .capabilities import JsonMode, capability_for
from .errors import (
    AuthError,
    BadRequest,
    JsonModeRejected,
    ProviderError,
    ProviderTimeout,
    RateLimited,
    ServerError,
    redact,
)

TIMEOUT_S = 90.0


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return float(response.headers.get("retry-after", ""))
    except ValueError:
        return None


class _HttpProvider(Provider):
    """Shared HTTP plumbing and error mapping."""

    def __init__(
        self,
        model: str,
        api_key: str,
        *,
        base_url: str,
        client: httpx.Client | None = None,
        timeout: float = TIMEOUT_S,
        **kwargs,
    ):
        super().__init__(model, capability_for(self.name, model), **kwargs)
        self._api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=timeout)

    def __repr__(self) -> str:  # never show the key
        return f"<{type(self).__name__} {self.label}>"

    def _post(self, url: str, headers: dict, body: dict) -> httpx.Response:
        try:
            response = self._client.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeout(f"{self.label}: timeout ({type(exc).__name__})") from None
        except httpx.TransportError as exc:
            raise ServerError(f"{self.label}: network error ({type(exc).__name__})") from None
        if response.status_code != 200:
            raise self._error_for(response)
        return response

    def _json(self, r: httpx.Response) -> dict:
        """The reply body as a JSON object. A proxy error page or a broken body is a server error,
        so the fallback chain can try again or move on."""
        try:
            data = r.json()
        except ValueError:
            raise ServerError(f"{self.label}: the reply is not JSON") from None
        if not isinstance(data, dict):
            raise ServerError(f"{self.label}: the reply is not a JSON object")
        return data

    def _error_for(self, r: httpx.Response) -> ProviderError:
        detail = redact(r.text, [self._api_key]).replace("\n", " ")[:300]
        msg = f"{self.label}: HTTP {r.status_code}: {detail}"
        code = r.status_code
        if code == 429:
            return RateLimited(msg, _retry_after(r))
        if code in (401, 403) or (code == 400 and "api key" in r.text.lower()):
            return AuthError(msg)
        if code == 408 or code >= 500:
            return ServerError(msg)
        error = BadRequest(msg)
        error.body = redact(r.text, [self._api_key])
        return error


class OpenAICompatProvider(_HttpProvider):
    """Chat completions API used by Groq and OpenRouter."""

    def __init__(self, name: str, model: str, api_key: str, *, base_url: str, **kwargs):
        self.name = name  # needed before the base class reads the capability table
        super().__init__(model, api_key, base_url=base_url, **kwargs)

    def _send(self, messages, *, json_mode, schema_json, temperature, max_tokens) -> RawReply:
        body: dict = {"model": self.model, "messages": messages, "temperature": temperature}
        if max_tokens:
            body["max_tokens"] = max_tokens
        if json_mode == JsonMode.OBJECT:
            body["response_format"] = {"type": "json_object"}
        elif json_mode == JsonMode.SCHEMA and schema_json:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reply", "strict": True, "schema": schema_json},
            }
        try:
            r = self._post(
                f"{self.base_url}/chat/completions",
                {"Authorization": f"Bearer {self._api_key}"},
                body,
            )
        except BadRequest as exc:
            # Groq: the provider checked the model's JSON and refused it, but returns it.
            failed = _failed_generation(exc)
            if failed is not None:
                raise JsonModeRejected(str(exc), failed) from None
            raise
        data = self._json(r)
        if "choices" not in data:  # OpenRouter can answer 200 with an error object
            error = data.get("error") or {}
            code = error.get("code")
            reason = error.get("message", "no choices in reply")
            msg = redact(f"{self.label}: {reason}", [self._api_key])
            if code == 429:
                raise RateLimited(msg)
            raise ServerError(msg)
        choices = data["choices"]
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ServerError(f"{self.label}: the reply has no answer")
        message = choices[0].get("message") or {}
        usage = data.get("usage") or {}
        return RawReply(
            text=message.get("content") or "",
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )


def _failed_generation(exc: BadRequest) -> str | None:
    """Model text from a Groq ``json_validate_failed`` error, or None for other errors."""
    if "json_validate_failed" not in exc.body:
        return None
    try:
        return json.loads(exc.body)["error"].get("failed_generation") or ""
    except (ValueError, KeyError, AttributeError, TypeError):
        return ""


class GeminiProvider(_HttpProvider):
    name = "gemini"

    def __init__(self, model: str, api_key: str, *, base_url: str | None = None, **kwargs):
        super().__init__(
            model,
            api_key,
            base_url=base_url or "https://generativelanguage.googleapis.com/v1beta",
            **kwargs,
        )

    def _send(self, messages, *, json_mode, schema_json, temperature, max_tokens) -> RawReply:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in messages
            if m["role"] != "system"
        ]
        config: dict = {"temperature": temperature}
        if max_tokens:
            config["maxOutputTokens"] = max_tokens
        if json_mode != JsonMode.NONE:
            config["responseMimeType"] = "application/json"
        body: dict = {"contents": contents, "generationConfig": config}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        r = self._post(
            f"{self.base_url}/models/{self.model}:generateContent",
            {"x-goog-api-key": self._api_key},
            body,
        )
        data = self._json(r)
        parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        usage = data.get("usageMetadata") or {}
        return RawReply(
            text=text,
            prompt_tokens=usage.get("promptTokenCount"),
            completion_tokens=(usage.get("candidatesTokenCount") or 0)
            + (usage.get("thoughtsTokenCount") or 0),
        )

"""Build providers from environment variables and wire the shared services."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping

import httpx

from .base import CallBudget, CallEvent, Provider, Services
from .cache import DiskCache
from .chain import FallbackChain
from .http_adapters import GeminiProvider, OpenAICompatProvider
from .limiter import RateLimiter, Window

KEY_ENV = {
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}
PREFERENCE = ["groq", "openrouter", "gemini"]  # order used when building chains

DEFAULT_MODELS = {
    "groq": "openai/gpt-oss-120b",
    "gemini": "gemini-2.5-flash",
    "openrouter": "nvidia/nemotron-3.5-super-vl:free",
}
BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}

# Free-tier limits. Groq: read from response headers on 2026-12-11. OpenRouter: the
# documented limit for free models (20 requests per minute), not measured. Gemini: a
# cautious guess, because the key in use is refused by the free tier.
LIMIT_WINDOWS: dict[str, list[Window]] = {
    "groq": [
        Window(60, max_tokens=8000),
        Window(86400, max_tokens=200_000),  # the limit that ran out on 2026-12-12
        Window(86400, max_requests=1000),
    ],
    "openrouter": [Window(60, max_requests=20)],
    "gemini": [Window(60, max_requests=10)],
}


def model_for(name: str, env: Mapping[str, str]) -> str:
    return env.get(f"FUNDFIT_{name.upper()}_MODEL") or DEFAULT_MODELS[name]


def build_providers(
    env: Mapping[str, str] | None = None,
    *,
    services: Services | None = None,
    client: httpx.Client | None = None,
    sleep: Callable[[float], None] | None = None,
    limiters: dict[str, RateLimiter] | None = None,
    private_limiters: frozenset[str] = frozenset(),
) -> list[Provider]:
    """One provider per key found in ``env``, in ``PREFERENCE`` order.

    ``limiters`` lets several sessions share one rate limiter per provider (a free key has
    one quota for everybody who uses it). A provider listed in ``private_limiters`` uses a
    key of its own session, so it gets its own limiter.
    """
    env = os.environ if env is None else env
    services = services or default_services(env)
    providers: list[Provider] = []
    for name in PREFERENCE:
        key = env.get(KEY_ENV[name])
        if not key:
            continue
        limiter = RateLimiter(LIMIT_WINDOWS[name], **({"sleep": sleep} if sleep else {}))
        if limiters is not None and name not in private_limiters:
            limiter = limiters.setdefault(name, limiter)
        common = {"limiter": limiter, "services": services}
        if client:
            common["client"] = client
        model = model_for(name, env)
        if name == "gemini":
            providers.append(GeminiProvider(model, key, **common))
        else:
            providers.append(
                OpenAICompatProvider(name, model, key, base_url=BASE_URLS[name], **common)
            )
    return providers


def default_services(
    env: Mapping[str, str] | None = None,
    observer: Callable[[CallEvent], None] | None = None,
    budget: CallBudget | None = None,
) -> Services:
    """``budget`` lets a caller keep one call budget for a whole visitor session."""
    env = os.environ if env is None else env
    return Services(
        cache=DiskCache.from_env(dict(env)),
        budget=budget or session_budget(env),
        observer=observer,
    )


def session_budget(env: Mapping[str, str] | None = None) -> CallBudget:
    env = os.environ if env is None else env
    return CallBudget(int(env.get("FUNDFIT_MAX_CALLS", "120")))


def extraction_chains(
    providers: list[Provider], *, sleep: Callable[[float], None] | None = None
) -> list[FallbackChain]:
    """Two chains whose first providers differ, so extraction uses two providers.

    Each chain falls back on the other providers. With a single provider, one chain.
    """
    kwargs = {"sleep": sleep} if sleep else {}
    chains = []
    for i in range(min(2, len(providers))):
        chains.append(FallbackChain(providers[i:] + providers[:i], **kwargs))
    return chains

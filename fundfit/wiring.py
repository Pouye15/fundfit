"""Build the models and tools of a run from environment variables."""

from __future__ import annotations

import os
from collections.abc import Mapping

from .graph import Deps
from .providers.registry import build_providers, default_services, extraction_chains
from .trace import Trace


class NoProviderError(RuntimeError):
    """No provider key was found."""


def deps_from_env(env: Mapping[str, str] | None = None, trace: Trace | None = None) -> Deps:
    """Two extraction chains starting on different providers; the first chain also matches
    and drafts. Every step uses the same provider objects, so they share the rate limiter,
    the cache, the call limit and the trace."""
    env = os.environ if env is None else env
    services = default_services(env, observer=trace)
    providers = build_providers(env, services=services)
    if not providers:
        raise NoProviderError(
            "no API key found: set GROQ_API_KEY, GEMINI_API_KEY or OPENROUTER_API_KEY"
        )
    chains = extraction_chains(providers)
    return Deps(extractors=chains, matcher=chains[0], drafter=chains[0], trace=trace)

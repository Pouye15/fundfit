"""Build the models and tools of a run from environment variables."""

from __future__ import annotations

import os
from collections.abc import Mapping

from .graph import Deps
from .providers.base import CallBudget
from .providers.limiter import RateLimiter
from .providers.registry import build_providers, default_services, extraction_chains
from .trace import Trace


class NoProviderError(RuntimeError):
    """No provider key was found."""


def deps_from_env(
    env: Mapping[str, str] | None = None,
    trace: Trace | None = None,
    *,
    shared_limiters: dict[str, RateLimiter] | None = None,
    own_key_providers: frozenset[str] = frozenset(),
    budget: CallBudget | None = None,
) -> Deps:
    """Two extraction chains starting on different providers; the first chain also matches
    and drafts. Every step uses the same provider objects, so they share the rate limiter,
    the cache, the call limit and the trace. ``shared_limiters`` is shared by all sessions
    of a hosted app; providers in ``own_key_providers`` use the visitor's own key."""
    env = os.environ if env is None else env
    services = default_services(env, observer=trace, budget=budget)
    providers = build_providers(
        env,
        services=services,
        limiters=shared_limiters,
        private_limiters=own_key_providers,
    )
    if not providers:
        raise NoProviderError(
            "no API key found: set GROQ_API_KEY, GEMINI_API_KEY or OPENROUTER_API_KEY"
        )
    chains = extraction_chains(providers)
    return Deps(extractors=chains, matcher=chains[0], drafter=chains[0], trace=trace)


class _NoModel:
    """Stands in for the models in sample mode: any call is a bug."""

    label = "no-model"

    def chat(self, *args, **kwargs):
        raise RuntimeError("Sample mode makes no model call.")


def offline_deps(trace: Trace | None = None) -> Deps:
    """Dependencies for precomputed results: the human decides, no model is ever called."""
    nothing = _NoModel()
    return Deps(extractors=[nothing], matcher=nothing, drafter=nothing, trace=trace)

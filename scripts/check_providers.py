"""Check which free model providers work today.

For each provider key found in the environment, run one small structured
extraction on a sample funding call and report: model, JSON validity, schema
validity, verbatim quotes, latency, tokens, rate-limit headers and errors.

Keys are read from environment variables only and are never printed.

Usage:
    python scripts/check_providers.py
    python scripts/check_providers.py --models groq:openai/gpt-oss-120b,gemini:gemini-2.5-flash
    python scripts/check_providers.py --json .cache/provider_check.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import httpx
from pydantic import BaseModel, ValidationError

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CALL = ROOT / "samples" / "calls" / "google_startups_africa.txt"

KEY_ENV = {
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}

# Open-weight models on Groq and OpenRouter, a Gemini Flash model, two free
# OpenRouter models. Names change often: see the catalogs with the keys of
# the user and override with --models.
CANDIDATES: list[tuple[str, str]] = [
    ("groq", "openai/gpt-oss-120b"),
    ("groq", "openai/gpt-oss-20b"),
    ("gemini", "gemini-2.5-flash"),
    ("gemini", "gemini-3.5-flash"),
    ("openrouter", "google/gemma-4-31b-it:free"),
    ("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
]

BASES = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
}

TIMEOUT_S = 90.0

SYSTEM = "You extract requirements from a funding call. Reply with one JSON object only."
TASK = """Read the funding call below and list its requirements.
Return JSON with this exact shape:
{"requirements": [{"kind": "eligibility|knockout|document|criterion|deadline",
"text": "short paraphrase", "quote": "exact words copied from the call"}]}
Rules: copy each quote verbatim from the call, do not change a single character.
Do not invent requirements. Use "knockout" for conditions that exclude an applicant.

CALL:
"""


class Req(BaseModel):
    kind: str
    text: str
    quote: str


class Out(BaseModel):
    requirements: list[Req]


@dataclass
class Result:
    provider: str
    model: str
    status: str = "skipped"  # ok | error | skipped
    detail: str = ""
    json_ok: bool = False
    schema_ok: bool = False
    n_requirements: int = 0
    n_verbatim: int = 0
    latency_s: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    rate_limit: dict[str, str] = field(default_factory=dict)


def redact(text: str, secrets: list[str]) -> str:
    """Remove any secret value from a string before it is shown."""
    for s in secrets:
        if s and len(s) >= 8:
            text = text.replace(s, "***")
    # Provider error messages can contain account identifiers: hide them too.
    return re.sub(r"\borg_[A-Za-z0-9]+", "org_***", text)


def rate_limit_headers(headers: httpx.Headers | dict[str, str]) -> dict[str, str]:
    """Keep only rate-limit related headers."""
    keep = {}
    for k, v in dict(headers).items():
        lk = k.lower()
        if "ratelimit" in lk or lk == "retry-after":
            keep[lk] = v
    return keep


def normalize(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def parse_json(content: str) -> dict | None:
    """Parse a JSON object, tolerating a Markdown fence around it."""
    content = content.strip()
    candidates = [content]
    fence = re.search(r"```(?:json)?\s*(.*?)```", content, re.S)
    if fence:
        candidates.append(fence.group(1).strip())
    if "{" in content and "}" in content:
        candidates.append(content[content.index("{") : content.rindex("}") + 1])
    for c in candidates:
        try:
            data = json.loads(c)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    return None


def count_verbatim(out: Out, call_text: str) -> int:
    hay = normalize(call_text)
    return sum(1 for r in out.requirements if r.quote and normalize(r.quote) in hay)


def call_openai_compatible(provider: str, model: str, key: str, prompt: str):
    body = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
    }
    r = httpx.post(
        f"{BASES[provider]}/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json=body,
        timeout=TIMEOUT_S,
    )
    return r, _openai_parts(r)


def _openai_parts(r: httpx.Response):
    if r.status_code != 200:
        return None, None, None
    data = r.json()
    content = (data["choices"][0].get("message") or {}).get("content") or ""
    usage = data.get("usage") or {}
    return content, usage.get("prompt_tokens"), usage.get("completion_tokens")


def call_gemini(model: str, key: str, prompt: str):
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    r = httpx.post(
        f"{BASES['gemini']}/models/{model}:generateContent",
        headers={"x-goog-api-key": key},
        json=body,
        timeout=TIMEOUT_S,
    )
    if r.status_code != 200:
        return r, (None, None, None)
    data = r.json()
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    content = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    usage = data.get("usageMetadata") or {}
    return r, (content, usage.get("promptTokenCount"), usage.get("candidatesTokenCount"))


def check_one(provider: str, model: str, key: str | None, call_text: str, secrets: list[str]):
    res = Result(provider=provider, model=model)
    if not key:
        res.detail = f"{KEY_ENV[provider]} is not set"
        return res
    prompt = TASK + call_text
    started = time.perf_counter()
    try:
        if provider == "gemini":
            r, parts = call_gemini(model, key, prompt)
        else:
            r, parts = call_openai_compatible(provider, model, key, prompt)
    except httpx.HTTPError as exc:
        res.status = "error"
        res.latency_s = round(time.perf_counter() - started, 2)
        res.detail = redact(f"{type(exc).__name__}: {exc}", secrets)[:200]
        return res
    res.latency_s = round(time.perf_counter() - started, 2)
    res.rate_limit = rate_limit_headers(r.headers)
    if r.status_code != 200:
        res.status = "error"
        res.detail = redact(f"HTTP {r.status_code}: {r.text}", secrets)[:200].replace("\n", " ")
        return res
    content, res.prompt_tokens, res.completion_tokens = parts
    res.status = "ok"
    data = parse_json(content or "")
    res.json_ok = data is not None
    if data is None:
        res.detail = "reply is not valid JSON"
        return res
    try:
        out = Out.model_validate(data)
    except ValidationError as exc:
        res.detail = f"schema errors: {exc.error_count()}"
        return res
    res.schema_ok = True
    res.n_requirements = len(out.requirements)
    res.n_verbatim = count_verbatim(out, call_text)
    return res


def parse_models(arg: str | None) -> list[tuple[str, str]]:
    if not arg:
        return CANDIDATES
    pairs = []
    for item in arg.split(","):
        provider, _, model = item.strip().partition(":")
        if provider not in KEY_ENV or not model:
            raise SystemExit(f"bad --models item: {item!r} (use provider:model)")
        pairs.append((provider, model))
    return pairs


def print_report(results: list[Result]) -> None:
    for r in results:
        if r.status == "skipped":
            print(f"[skip] {r.provider:<10} {r.model}  ({r.detail})")
            continue
        flag = "ok  " if r.status == "ok" and r.schema_ok else "FAIL"
        print(f"[{flag}] {r.provider:<10} {r.model}")
        print(f"       latency {r.latency_s}s | json {r.json_ok} | schema {r.schema_ok}", end="")
        if r.schema_ok:
            print(f" | requirements {r.n_requirements} | verbatim quotes {r.n_verbatim}", end="")
        print(f" | tokens in/out {r.prompt_tokens}/{r.completion_tokens}")
        limits = ", ".join(f"{k}={v}" for k, v in r.rate_limit.items()) or "none sent"
        print(f"       rate-limit headers: {limits}")
        if r.detail:
            print(f"       note: {r.detail}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--models", help="comma list of provider:model")
    ap.add_argument("--call", type=Path, default=DEFAULT_CALL, help="call text file")
    ap.add_argument("--json", type=Path, help="write results (no secrets) to this file")
    args = ap.parse_args(argv)

    call_text = args.call.read_text(encoding="utf-8")
    source = args.call.with_suffix(".url")
    origin = source.read_text().strip() if source.exists() else "n/a"
    print(f"Sample call: {args.call.name} (source: {origin})")
    keys = {p: os.environ.get(env) for p, env in KEY_ENV.items()}
    secrets = [k for k in keys.values() if k]
    print("Keys present: " + ", ".join(f"{p}={'yes' if keys[p] else 'no'}" for p in KEY_ENV))
    print()

    results = [check_one(p, m, keys[p], call_text, secrets) for p, m in parse_models(args.models)]
    print_report(results)

    usable = [r for r in results if r.status == "ok" and r.schema_ok]
    print(f"\nUsable today: {len(usable)} of {len(results)} tested/listed")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps([asdict(r) for r in results], indent=2), encoding="utf-8")
    return 0 if usable else 1


if __name__ == "__main__":
    sys.exit(main())

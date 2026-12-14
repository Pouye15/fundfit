"""HTTP adapters against a mocked transport (no network)."""

import json

import httpx
import pytest
from pydantic import BaseModel

from fundfit.providers.errors import AuthError, ProviderTimeout, RateLimited, ServerError
from fundfit.providers.http_adapters import GeminiProvider, OpenAICompatProvider
from fundfit.providers.registry import build_providers, extraction_chains

KEY = "sk-test-secret-0123456789"
MSGS = [{"role": "system", "content": "be brief"}, {"role": "user", "content": "item please"}]


class Item(BaseModel):
    name: str
    n: int


GOOD = json.dumps({"name": "a", "n": 1})


def client_with(handler):
    sent = []

    def wrapper(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return handler(request, len(sent))

    return httpx.Client(transport=httpx.MockTransport(wrapper)), sent


def openai_reply(text, usage=(11, 7)):
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": text}}],
            "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1]},
        },
    )


def groq(client, model="openai/gpt-oss-120b", **kw):
    return OpenAICompatProvider(
        "groq", model, KEY, base_url="https://api.groq.com/openai/v1", client=client, **kw
    )


def test_openai_request_shape_and_usage():
    client, sent = client_with(lambda r, n: openai_reply(GOOD))
    parsed, usage = groq(client).chat(MSGS, Item, max_tokens=500)
    assert parsed.n == 1 and (usage.prompt_tokens, usage.completion_tokens) == (11, 7)
    request = sent[0]
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    body = json.loads(request.content)
    assert body["model"] == "openai/gpt-oss-120b" and body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"} and body["max_tokens"] == 500


def test_unknown_model_gets_no_response_format():
    client, sent = client_with(lambda r, n: openai_reply(GOOD))
    groq(client, model="some/new-model").chat(MSGS, Item)
    assert "response_format" not in json.loads(sent[0].content)


def test_schema_mode_sends_strict_json_schema():
    from fundfit.providers.capabilities import Capability, JsonMode

    client, sent = client_with(lambda r, n: openai_reply(GOOD))
    p = groq(client)
    p.capability = Capability(JsonMode.SCHEMA)
    p.chat(MSGS, Item)
    rf = json.loads(sent[0].content)["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    assert "name" in rf["json_schema"]["schema"]["properties"]


def test_429_maps_to_rate_limited_with_retry_after():
    response = httpx.Response(429, headers={"retry-after": "7"}, text="x")
    client, _ = client_with(lambda r, n: response)
    with pytest.raises(RateLimited) as err:
        groq(client).chat(MSGS, Item)
    assert err.value.retry_after == 7 and err.value.retryable


def test_5xx_timeout_and_network_errors_are_retryable():
    client, _ = client_with(lambda r, n: httpx.Response(503, text="down"))
    with pytest.raises(ServerError):
        groq(client).chat(MSGS, Item)

    def timeout(request, n):
        raise httpx.ReadTimeout("slow", request=request)

    client, _ = client_with(timeout)
    with pytest.raises(ProviderTimeout):
        groq(client).chat(MSGS, Item)

    def refused(request, n):
        raise httpx.ConnectError("no route", request=request)

    client, _ = client_with(refused)
    with pytest.raises(ServerError):
        groq(client).chat(MSGS, Item)


def test_auth_errors():
    client, _ = client_with(lambda r, n: httpx.Response(403, text="free tier not available"))
    with pytest.raises(AuthError):
        groq(client).chat(MSGS, Item)


def test_errors_never_contain_the_key_or_account_ids():
    body = f"bad key {KEY} for organization `org_01abcXYZ9`"
    client, _ = client_with(lambda r, n: httpx.Response(401, text=body))
    p = groq(client)
    with pytest.raises(AuthError) as err:
        p.chat(MSGS, Item)
    assert KEY not in str(err.value) and "org_01abcXYZ9" not in str(err.value)
    assert KEY not in repr(p)


def test_groq_rejected_json_is_recovered_through_the_repair_loop():
    bad = {
        "error": {
            "message": "Failed to validate JSON.",
            "code": "json_validate_failed",
            "failed_generation": '{"name": "a", "n": 1,}',  # trailing comma
        }
    }

    def handler(request, n):
        if n == 1:
            return httpx.Response(400, json=bad)
        return openai_reply(GOOD)

    client, sent = client_with(handler)
    parsed, usage = groq(client, model="openai/gpt-oss-20b").chat(MSGS, Item)
    assert parsed.n == 1 and usage.calls == 2
    second = json.loads(sent[1].content)
    assert "response_format" not in second  # JSON mode is dropped after the refusal
    assert second["messages"][-2]["content"] == '{"name": "a", "n": 1,}'


def test_openrouter_200_with_error_object_is_a_rate_limit():
    client, _ = client_with(
        lambda r, n: httpx.Response(200, json={"error": {"code": 429, "message": "upstream"}})
    )
    p = OpenAICompatProvider(
        "openrouter", "x/y:free", KEY, base_url="https://openrouter.ai/api/v1", client=client
    )
    with pytest.raises(RateLimited):
        p.chat(MSGS, Item)


def test_empty_content_goes_to_repair_not_crash():
    replies = iter([openai_reply(""), openai_reply(GOOD)])
    client, _ = client_with(lambda r, n: next(replies))
    parsed, usage = groq(client).chat(MSGS, Item)
    assert parsed.n == 1 and usage.repairs == 1


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>Bad gateway</html>"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json=["not", "an", "object"]),
    ],
)
def test_broken_replies_are_server_errors_not_crashes(response):
    client, _ = client_with(lambda r, n: response)
    with pytest.raises(ServerError):
        groq(client).chat(MSGS, Item)


# --------------------------------------------------------------------- Gemini


def gemini_reply(text, thoughts=0):
    return httpx.Response(
        200,
        json={
            "candidates": [
                {"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": text}]}}
            ],
            "usageMetadata": {
                "promptTokenCount": 20,
                "candidatesTokenCount": 8,
                "thoughtsTokenCount": thoughts,
            },
        },
    )


def test_gemini_request_shape_and_reply():
    client, sent = client_with(lambda r, n: gemini_reply(GOOD, thoughts=30))
    p = GeminiProvider("gemini-2.5-flash", KEY, client=client)
    parsed, usage = p.chat(MSGS, Item, max_tokens=900)
    assert parsed.n == 1 and (usage.prompt_tokens, usage.completion_tokens) == (20, 38)
    request = sent[0]
    assert request.url.path.endswith("/models/gemini-2.5-flash:generateContent")
    assert request.headers["x-goog-api-key"] == KEY and KEY not in str(request.url)
    body = json.loads(request.content)
    assert body["generationConfig"] == {
        "temperature": 0,
        "maxOutputTokens": 900,
        "responseMimeType": "application/json",
    }
    assert "be brief" in body["systemInstruction"]["parts"][0]["text"]
    assert body["contents"] == [{"role": "user", "parts": [{"text": "item please"}]}]


def test_gemini_free_tier_refusal_is_an_auth_error():
    msg = "The Gemini API free tier is not available for this project."
    client, _ = client_with(lambda r, n: httpx.Response(403, json={"error": {"message": msg}}))
    with pytest.raises(AuthError):
        GeminiProvider("gemini-2.5-flash", KEY, client=client).chat(MSGS, Item)


def test_gemini_invalid_key_reported_as_400_is_an_auth_error():
    client, _ = client_with(lambda r, n: httpx.Response(400, text="API key not valid."))
    with pytest.raises(AuthError):
        GeminiProvider("gemini-2.5-flash", KEY, client=client).chat(MSGS, Item)


def test_gemini_repair_turns_use_model_role():
    replies = iter([gemini_reply("oops"), gemini_reply(GOOD)])
    client, sent = client_with(lambda r, n: next(replies))
    GeminiProvider("gemini-2.5-flash", KEY, client=client).chat(MSGS, Item)
    roles = [c["role"] for c in json.loads(sent[1].content)["contents"]]
    assert roles == ["user", "model", "user"]


# -------------------------------------------------------------------- registry


def test_registry_builds_one_provider_per_key_in_preference_order():
    env = {"GEMINI_API_KEY": KEY, "GROQ_API_KEY": KEY, "FUNDFIT_CACHE": "off"}
    providers = build_providers(env)
    assert [p.name for p in providers] == ["groq", "gemini"]
    assert providers[0].limiter.windows[0].max_tokens == 8000  # Groq per-minute token limit
    assert KEY not in repr(providers)


def test_registry_model_override_and_no_keys():
    env = {"OPENROUTER_API_KEY": KEY, "FUNDFIT_OPENROUTER_MODEL": "a/b:free"}
    (p,) = build_providers(env)
    assert p.label == "openrouter:a/b:free"
    assert build_providers({}) == []


def test_extraction_chains_start_with_different_providers():
    env = {"GROQ_API_KEY": KEY, "OPENROUTER_API_KEY": KEY, "GEMINI_API_KEY": KEY}
    chains = extraction_chains(build_providers(env))
    assert [c.providers[0].name for c in chains] == ["groq", "openrouter"]
    assert {p.name for p in chains[1].providers} == {"groq", "openrouter", "gemini"}
    assert len(extraction_chains(build_providers({"GROQ_API_KEY": KEY}))) == 1

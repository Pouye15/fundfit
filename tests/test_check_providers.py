import importlib.util
import sys
from pathlib import Path

import httpx

SPEC = importlib.util.spec_from_file_location(
    "check_providers", Path(__file__).resolve().parent.parent / "scripts" / "check_providers.py"
)
cp = importlib.util.module_from_spec(SPEC)
sys.modules["check_providers"] = cp
SPEC.loader.exec_module(cp)


def test_redact_removes_secret_values():
    assert cp.redact("bad key sk-abcdef123456 here", ["sk-abcdef123456"]) == "bad key *** here"


def test_redact_hides_account_identifiers():
    assert cp.redact("in organization `org_01abcXYZ9` tier", []) == "in organization `org_***` tier"


def test_redact_ignores_empty_or_short_values():
    assert cp.redact("abc", ["", "ab"]) == "abc"


def test_rate_limit_headers_filter():
    headers = httpx.Headers(
        {"x-ratelimit-remaining-requests": "9", "content-type": "text/plain", "retry-after": "3"}
    )
    assert cp.rate_limit_headers(headers) == {
        "x-ratelimit-remaining-requests": "9",
        "retry-after": "3",
    }


def test_parse_json_plain_fenced_and_garbage():
    assert cp.parse_json('{"a": 1}') == {"a": 1}
    assert cp.parse_json('Here:\n```json\n{"a": 2}\n```') == {"a": 2}
    assert cp.parse_json("no json at all") is None


def test_count_verbatim_tolerates_spaces_and_curly_quotes():
    out = cp.Out(
        requirements=[
            cp.Req(kind="eligibility", text="t", quote="Google’s   programs"),
            cp.Req(kind="eligibility", text="t", quote="invented words"),
        ]
    )
    assert cp.count_verbatim(out, "the best of Google's programs and more") == 1


def test_parse_models_rejects_bad_items():
    assert cp.parse_models("groq:m1,gemini:m2") == [("groq", "m1"), ("gemini", "m2")]


def test_missing_key_is_skipped():
    res = cp.check_one("groq", "m", None, "text", [])
    assert res.status == "skipped"
    assert "GROQ_API_KEY" in res.detail

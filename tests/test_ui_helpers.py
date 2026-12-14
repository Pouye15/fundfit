from fundfit.schemas import Requirement
from fundfit.ui_helpers import (
    facts_from_text,
    facts_to_text,
    highlight_html,
    md_escape,
    merge_env,
    requirement_labels,
)


def req(rid, quote, start, **kw):
    base = dict(
        id=rid, text="t", quote=quote, kind="knockout", start=start,
        end=start + len(quote), confidence="high", found_by=["a:b"],
    )  # fmt: skip
    return Requirement(**{**base, **kw})


def test_html_in_call_text_is_escaped():
    text = "Hello <script>alert(1)</script> world must apply"
    out = highlight_html(text, [req("R1", "must apply", text.index("must apply"))])
    assert "<script>" not in out
    assert "&lt;script&gt;" in out
    assert "<mark" in out


def test_overlapping_highlights_do_not_break():
    text = "x" * 5 + "abcdefghij" + "y" * 5
    a = req("R1", "abcdefg", 5)
    b = req("R2", "efghij", 9)
    out = highlight_html(text, [a, b])
    assert out.count("<mark") <= 2
    assert "abcdefg" in out.replace("<", "").replace(">", "") or "abc" in out


def test_labels_for_soft_and_informative():
    soft = req("R1", "q" * 20, 0, soft=True, kind="eligibility")
    assert "Preference, not a knockout" in requirement_labels(soft)
    labels = requirement_labels(req("R2", "q" * 20, 0, kind="deadline"))
    assert any("Informative" in x for x in labels)


def test_md_escape_neutralises_markup():
    out = md_escape("**bold** [x](y) $a$ :red[z] <b>")
    for ch in "*[]$:<":
        assert "\\" + ch in out


def test_facts_roundtrip():
    facts = facts_from_text("  first fact \n\nsecond fact\n")
    assert [f.id for f in facts] == ["F1", "F2"]
    assert facts_from_text(facts_to_text(facts)) == facts


def test_hosting_secrets_complete_the_environment():
    env = merge_env({"GROQ_API_KEY": "from-env"}, {"GROQ_API_KEY": "x", "FUNDFIT_HOSTED": 1})
    assert env["GROQ_API_KEY"] == "from-env"
    assert env["FUNDFIT_HOSTED"] == "1"
    assert "OTHER" not in merge_env({}, {"OTHER": "y"})


def test_unexpected_errors_get_a_generic_message():
    from fundfit.ui_helpers import friendly_error

    assert friendly_error(ValueError("the call text is empty")) == "the call text is empty"
    message = friendly_error(IndexError("list index out of range"))
    assert "index" not in message and "sample mode" in message

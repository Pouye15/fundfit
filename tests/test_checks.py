import pytest

from fundfit.checks import (
    check_draft,
    check_sentence,
    currencies,
    exportable,
    months,
    numbers,
    proper_nouns,
)
from fundfit.schemas import Draft, DraftSentence, Fact

FACTS = [
    Fact(id="F1", text="We run a mobile payments startup in Dakar, Senegal."),
    Fact(id="F2", text="The team has 3 employees and 1,200 active users."),
    Fact(id="F3", text="We raised $5,000 in 2024 and 40% of users pay monthly."),
    Fact(id="F4", text="Founded on 2023-03-18; pilot in Thiès started in June."),
]
BY_ID = {f.id: f for f in FACTS}


def check(text, ids, question=""):
    return check_sentence(DraftSentence(text=text, fact_ids=ids), BY_ID, question)


def test_supported_sentence_passes():
    assert check("We run a mobile payments startup in Dakar.", ["F1"]) == (False, [])
    assert check("Our team has 3 employees.", ["F2"]) == (False, [])


def test_invented_number_is_flagged():
    bad, issues = check("Our team has 12 employees.", ["F2"])
    assert bad and issues == ["number '12' is not in the cited facts"]


def test_number_in_a_fact_that_is_not_cited_is_flagged():
    bad, issues = check("We have 1,200 active users.", ["F1"])
    assert bad and "number '1200'" in issues[0]


@pytest.mark.parametrize(
    "text",
    [
        "We have 1200 users.",
        "We have 1.200 users.",
        "We have 1 200  users.".replace("1 200", "1 200"),
        "Three employees work here.",
    ],
)
def test_number_formats_are_compared_in_canonical_form(text):
    ids = ["F2"]
    assert check(text, ids)[0] is False


def test_spelled_out_and_percent_forms():
    assert numbers("twenty-five people and forty percent") == {"25", "40%"}
    assert numbers("1,5 million and 2.50") == {"1.5", "million", "2.5"}
    assert not check("Forty percent of users pay.", ["F3"])[0]
    assert check("Fifty percent of users pay.", ["F3"])[0]
    assert check("40 users pay.", ["F3"])[0]  # the fact says 40%, not 40 users


def test_one_is_not_treated_as_a_number():
    assert numbers("one of the founders, a team") == set()


def test_currency_amounts_and_symbols():
    assert not check("We raised $5,000.", ["F3"])[0]
    assert not check("We raised 5000 dollars.", ["F3"])[0]
    bad, issues = check("We raised €5,000.", ["F3"])
    assert bad and any("currency 'eur'" in i for i in issues)
    assert currencies("12 000 FCFA and 3 euros") == {"xof", "eur"}


def test_dates_and_months():
    assert not check("We started in June.", ["F4"])[0]
    assert not check("We were founded on March 18, 2023.", ["F4"])[0]
    bad, issues = check("We started in April.", ["F4"])
    assert bad and "month 'apr'" in issues[0]
    assert months("we may grow, May 2026, 12 May") == {"may"}
    assert months("we may grow") == set()


def test_invented_proper_noun_is_flagged():
    bad, issues = check("We partner with Acme in Dakar.", ["F1"])
    assert bad and issues == ["name 'acme' is not in the cited facts"]


def test_names_with_accents_possessive_and_hyphen_match():
    assert not check("Our pilot in Thies grew.", ["F4"])[0]
    assert not check("Dakar's startup scene helps.", ["F1"])[0]
    assert not check("A Dakar-based company.", ["F1"])[0]


def test_acronyms_are_names():
    bad, issues = check("Our CTO built the payments product.", ["F1"])
    assert bad and "name 'cto'" in issues[0]
    assert proper_nouns("We use AI.") == {"ai"}


def test_sentence_start_and_pronoun_i_are_not_names():
    assert proper_nouns("Founded in 2023, we grow. I think so. Our team is small.") == set()
    assert proper_nouns("Orange Corners helps us.") == {"orange", "corners"}
    assert proper_nouns("Acme builds payments.") == {"acme"}  # an invented name at the start
    assert proper_nouns("Then we met Kofi in Accra.") == {"kofi", "accra"}


def test_name_taken_from_the_question_is_allowed():
    q = "Why do you want to join Orange Corners?"
    assert not check("We want to join Orange Corners from Dakar.", ["F1"], q)[0]
    assert check("We want to join Orange Corners from Dakar.", ["F1"])[0]


def test_no_fact_cited_is_flagged():
    bad, issues = check("We are a fast growing company.", [])
    assert bad and issues == ["cites no fact"]


def test_nonexistent_fact_id_is_flagged_and_does_not_cover_claims():
    bad, issues = check("We have 12 employees.", ["F9"])
    assert bad and "do not exist: F9" in issues[0]


def test_marked_gap_is_allowed_without_facts():
    assert check("[MISSING: monthly revenue in 2025]", []) == (False, [])


def test_fact_references_in_text_are_ignored():
    assert not check("We run a payments startup in Dakar [F1].", ["F1"])[0]


def test_several_issues_in_one_sentence():
    bad, issues = check("Acme has 99 employees in Nairobi.", ["F2"])
    assert bad and len(issues) == 3


def test_check_draft_fills_flags_text_and_keeps_edits():
    draft = Draft(
        question="Describe your startup",
        sentences=[
            DraftSentence(text="We run a mobile payments startup in Dakar.", fact_ids=["F1"]),
            DraftSentence(text="We grew 300% last year.", fact_ids=["F2"]),
            DraftSentence(text="We grew 300% last year.", fact_ids=["F2"], edited=True),
            DraftSentence(text="[MISSING: revenue]"),
        ],
    )
    checked = check_draft(draft, FACTS)
    assert [s.unsupported for s in checked.sentences] == [False, True, True, False]
    assert checked.flags[0].startswith("Sentence 2: number '300%'")
    assert checked.text.startswith("We run a mobile payments startup in Dakar. We grew")
    kept = exportable(checked)
    assert [s.text for s in kept] == [
        "We run a mobile payments startup in Dakar.",
        "We grew 300% last year.",  # the edited one
        "[MISSING: revenue]",
    ]
    assert kept[1].edited


def test_check_draft_does_not_change_the_input():
    sentence = DraftSentence(text="We have 12 users.", fact_ids=["F2"])
    draft = Draft(question="q", sentences=[sentence])
    check_draft(draft, FACTS)
    assert draft.sentences[0].unsupported is False and draft.flags == []


def test_claims_about_the_program_are_flagged():
    """The drafter never sees the call: from a stored sample, an invented program focus."""
    text = "We are a payments app in Dakar, which aligns with the program's focus on fintech."
    bad, issues = check(text, ["F1"])
    assert bad and "speaks about the program ('program')" in issues[-1]
    assert check("This accelerator would help us grow.", ["F1"])[0]
    assert check("We applied to the call last year.", ["F1"])[0]


def test_program_words_found_in_the_cited_facts_are_allowed():
    facts = {"F1": Fact(id="F1", text="We have not received any grant so far.")}
    sentence = DraftSentence(text="We have not received any grant so far.", fact_ids=["F1"])
    assert check_sentence(sentence, facts) == (False, [])


def test_text_after_a_marked_gap_is_checked():
    assert check("[MISSING: revenue in 2025]", []) == (False, [])
    bad, issues = check("[MISSING: revenue] We have 900 clients.", [])
    assert bad and issues == ["cites no fact"]

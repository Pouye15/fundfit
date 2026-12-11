import pytest

from fundfit.citations import find_quote, normalize, similarity

SOURCE = (
    "Entry criteria\n"
    "- Startups demonstrating traction, ideally growth-stage startups\n"
    "- Deeply technical, preferably leveraging technologies like machine learning and AI\n"
    "- Commitment from CTO and/or technical roles to participate in all sessions\n"
)


def sliced(source, match):
    return source[match.start : match.end]


def test_exact_match_returns_original_span():
    q = "Deeply technical, preferably leveraging technologies like machine learning and AI"
    m = find_quote(SOURCE, q)
    assert m and not m.approx and m.similarity == 1.0
    assert sliced(SOURCE, m) == q


def test_case_and_whitespace_are_ignored():
    m = find_quote(SOURCE, "DEEPLY   technical,\npreferably leveraging")
    assert m and not m.approx
    assert sliced(SOURCE, m) == "Deeply technical, preferably leveraging"


def test_curly_quotes_and_dashes():
    src = "Google’s programs are “equity‑free” for all startups."
    m = find_quote(src, 'Google\'s programs are "equity-free" for all startups.')
    assert m and not m.approx
    assert sliced(src, m) == src


def test_en_dash_and_nbsp():
    src = "Team of 2–3 founders is required"
    m = find_quote(src, "team of 2-3 founders is required")
    assert m and not m.approx


def test_hyphenation_at_line_end_is_joined():
    src = "We support inno-\nvation in early stage companies."
    m = find_quote(src, "support innovation in early stage")
    assert m and not m.approx
    assert sliced(src, m) == "support inno-\nvation in early stage"


def test_real_hyphen_broken_across_lines_is_kept():
    src = "A well-\nknown founder may apply."
    m = find_quote(src, "a well-known founder may apply")
    assert m and not m.approx


def test_soft_hyphen_and_zero_width_are_dropped():
    src = "Eligi­ble start​ups only"
    assert find_quote(src, "eligible startups only")


def test_accents_and_ligatures():
    src = "Les start-ups doivent être immatriculées. Ofﬁcial list."
    assert find_quote(src, "doivent etre immatriculees")
    assert find_quote(src, "official list")
    decomposed = "établie depuis 2 ans"
    assert find_quote(decomposed, "établie depuis 2 ans")


def test_first_occurrence_is_returned():
    src = "Apply now. Apply now."
    m = find_quote(src, "apply now")
    assert (m.start, m.end) == (0, 9)


def test_quote_not_in_text_returns_none():
    assert find_quote(SOURCE, "Founders must be under 30 years old and based in Kenya") is None


def test_empty_quote_returns_none():
    assert find_quote(SOURCE, "") is None
    assert find_quote(SOURCE, "   \n ") is None


def test_ellipsis_quote_is_not_matched():
    assert find_quote(SOURCE, "Startups demonstrating traction ... defensible growth") is None


def test_fuzzy_match_is_marked_approx():
    src = "Applicants must be registered legal entities operating in at least one African country."
    q = "Applicants must be registered legal entities operating in at least one African contry."
    m = find_quote(src, q)
    assert m and m.approx and m.similarity >= 0.92
    assert sliced(src, m).startswith("Applicants must be registered")


def test_fuzzy_below_threshold_is_rejected():
    src = "Applicants must be registered legal entities operating in at least one African country."
    q = "Applicants should be incorporated companies working in several countries of Africa."
    assert find_quote(src, q) is None


def test_short_quote_never_fuzzy():
    assert find_quote("Deadline: March 18, 2026", "Deadlin: Mar 18") is None


def test_fuzzy_span_stays_inside_text_at_edges():
    src = "Founders must be at least 18 years old to apply to this programme"
    q = "Founders must be at least 18 yeers old to apply to this programme"
    m = find_quote(src, q)
    assert m and 0 <= m.start < m.end <= len(src)


@pytest.mark.parametrize("q", ["traction", "growth-stage startups", "CTO and/or technical"])
def test_short_exact_quotes_work(q):
    m = find_quote(SOURCE, q)
    assert m and sliced(SOURCE, m).lower() == q.lower()


def test_normalize_maps_every_char_to_original_index():
    n = normalize("A  b\n\nC")
    assert n.text == "a b c"
    assert len(n.index) == len(n.text)
    assert n.index[0] == 0


def test_similarity():
    assert similarity("Equity-free support", "equity free support") > 0.9
    assert similarity("abc", "") == 0.0

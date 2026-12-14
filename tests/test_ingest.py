import httpx
import pytest

from fundfit.ingest import (
    IngestError,
    check_public_url,
    clean_text,
    fetch_url_text,
    text_from_html,
    text_from_pdf,
)

PUBLIC = lambda host: ["93.184.216.34"]  # noqa: E731


def make_pdf(text: str) -> bytes:
    """A tiny one-page PDF with a text layer, built by hand."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out


def test_pdf_text_layer_is_read():
    assert "Applicants must be registered" in text_from_pdf(
        make_pdf("Applicants must be registered")
    )


def test_pdf_errors_are_friendly():
    with pytest.raises(IngestError, match="could not be read"):
        text_from_pdf(b"not a pdf at all")
    import io

    from pypdf import PdfWriter

    blank = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.write(blank)
    with pytest.raises(IngestError, match="no text layer"):
        text_from_pdf(blank.getvalue())


def test_html_is_reduced_to_its_main_text():
    html = (
        "<html><body><nav>menu menu</nav><article><h1>Call</h1>"
        + "<p>Founders must be at least 18 years old and live in Africa. </p>" * 6
        + "</article></body></html>"
    )
    assert "at least 18 years old" in text_from_html(html)
    with pytest.raises(IngestError):
        text_from_html("<html><body></body></html>")


def test_clean_text_keeps_words():
    assert clean_text("a\r\nb c\x00\n\n\n\nd  \n") == "a\nb c\n\nd"


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.org/x",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "http://user:pass@example.org/",
        "https://example.org:8443/",
        "https:///nohost",
    ],
)
def test_bad_addresses_are_refused(url):
    with pytest.raises(IngestError):
        check_public_url(url, PUBLIC)


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "10.0.0.5", "192.168.1.9", "169.254.169.254", "::1", "fe80::1"]
)
def test_private_addresses_are_refused(address):
    with pytest.raises(IngestError, match="public"):
        check_public_url("https://internal.example/", lambda host: [address])


def test_a_host_with_one_private_address_is_refused():
    with pytest.raises(IngestError):
        check_public_url("https://x.example/", lambda host: ["93.184.216.34", "10.0.0.1"])


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_page_is_downloaded_and_final_address_returned():
    page = "<html><body><article>" + "<p>Applicants must have a registered company.</p>" * 8
    client = client_for(
        lambda r: httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text=page + "</article></body></html>",
        )
    )
    text, final = fetch_url_text("https://example.org/call", client=client, resolver=PUBLIC)
    assert "registered company" in text and final == "https://example.org/call"


def test_pdf_over_http_is_read():
    client = client_for(
        lambda r: httpx.Response(
            200, headers={"content-type": "application/pdf"}, content=make_pdf("Pitch deck needed")
        )
    )
    text, _ = fetch_url_text("https://example.org/call.pdf", client=client, resolver=PUBLIC)
    assert "Pitch deck needed" in text


def test_redirect_to_a_private_host_is_refused():
    def handler(request):
        if request.url.host == "example.org":
            return httpx.Response(302, headers={"location": "http://internal.test/secret"})
        return httpx.Response(200, text="should never be fetched")

    def resolver(host):
        return ["10.0.0.9"] if host == "internal.test" else ["93.184.216.34"]

    with pytest.raises(IngestError, match="public"):
        fetch_url_text("https://example.org/a", client=client_for(handler), resolver=resolver)


def test_too_many_redirects_errors_and_http_errors():
    loop = client_for(lambda r: httpx.Response(302, headers={"location": "https://example.org/b"}))
    with pytest.raises(IngestError, match="too many"):
        fetch_url_text("https://example.org/a", client=loop, resolver=PUBLIC)
    forbidden = client_for(lambda r: httpx.Response(403, text="no"))
    with pytest.raises(IngestError, match="HTTP 403"):
        fetch_url_text("https://example.org/a", client=forbidden, resolver=PUBLIC)


def test_huge_and_unsupported_files_are_refused():
    html = {"content-type": "text/html"}
    big = client_for(lambda r: httpx.Response(200, headers=html, content=b"x" * 3_100_000))
    with pytest.raises(IngestError, match="too large"):
        fetch_url_text("https://example.org/a", client=big, resolver=PUBLIC)
    png = {"content-type": "image/png"}
    image = client_for(lambda r: httpx.Response(200, headers=png, content=b"x"))
    with pytest.raises(IngestError, match="not supported"):
        fetch_url_text("https://example.org/a", client=image, resolver=PUBLIC)


def test_timeouts_are_reported_without_internals():
    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(IngestError, match="too long"):
        fetch_url_text("https://example.org/a", client=client_for(slow), resolver=PUBLIC)


def test_navigation_and_repeated_lines_are_removed():
    raw = (
        "Africa\nA three-month program for startups.\nAfrica\nAbout the program\n"
        "About the program\n   \nApply now\nEntry criteria\n\nEntry criteria\n"
        "- March 18, 2026 Applications Close Add to calendar\n"
    )
    out = clean_text(raw)
    assert out.count("Africa") == 1
    assert out.count("About the program") == 1
    assert out.count("Entry criteria") == 1
    assert "Apply now" not in out and "calendar" not in out
    assert "- March 18, 2026 Applications Close" in out


def test_repeats_far_from_the_top_and_sentences_are_kept():
    filler = "\n".join(f"Condition number {i} applies to every applicant." for i in range(12))
    raw = f"Intro\n{filler}\nKenya\nOther rule.\nKenya\nYou must apply online."
    out = clean_text(raw)
    assert out.count("Kenya") == 2
    assert out.endswith("You must apply online.")


def test_bidirectional_overrides_are_removed():
    from fundfit.ingest import clean_text

    assert clean_text("Deadline \u202e31 March\u202c now") == "Deadline 31 March now"

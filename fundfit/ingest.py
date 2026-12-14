"""Read a funding call from pasted text, a PDF or a public web page.

The URL reader is used by a hosted app, so it refuses anything that is not a public web
address: other schemes, unusual ports, and hosts that resolve to private, loopback or
link-local addresses (the address is checked at every redirect). Known limit: the address is
resolved before the connection, so a hostile DNS server could still answer differently the
second time. Do not deploy the app inside a private network.
"""

from __future__ import annotations

import io
import ipaddress
import re
import socket
from collections.abc import Callable
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura
from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_BYTES = 3_000_000
MAX_REDIRECTS = 3
ALLOWED_PORTS = {80, 443}
TIMEOUT_S = 20.0
USER_AGENT = "FundFit/0.1 (hackathon demo; reads one public page when asked)"


# Buttons and menu entries that web extraction keeps. A whole line must equal one of them.
NAVIGATION_LINES = {
    "add to calendar", "apply now", "back to top", "find out more", "home", "learn more",
    "log in", "menu", "read more", "search", "share", "sign in", "skip to content",
    "skip to main content",
}  # fmt: skip
HEADER_LINES = 10  # page title and breadcrumb live here
HEADER_WORDS = 3


class IngestError(ValueError):
    """The call could not be read. The message is safe to show to the user."""


def clean_text(text: str) -> str:
    """Normalize line breaks, remove control characters, navigation lines and repeated lines.

    Sentences are never rewritten: only whole lines are removed (plus a trailing
    "Add to calendar" button label). See ``drop_noise_lines`` for the rules.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = re.sub(r"[\u202a-\u202e\u2066-\u2069]", "", text)  # bidi overrides reorder display
    text = drop_noise_lines(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def drop_noise_lines(text: str) -> str:
    """Remove what web pages add around the content. Three conservative rules:

    1. a line that is only a button or menu label (``NAVIGATION_LINES``);
    2. a line identical to the previous non-empty line;
    3. near the top only, a short line that repeats an earlier one (title and breadcrumb).
    """
    kept: list[str] = []
    seen: list[str] = []  # non-empty lines kept so far, case-folded
    for raw in text.split("\n"):
        line = re.sub(r"\s+add to calendar$", "", raw.rstrip(), flags=re.IGNORECASE)
        key = " ".join(line.split()).casefold()
        if not key:
            kept.append("")
            continue
        if key.lstrip("-•* ") in NAVIGATION_LINES:
            continue
        if seen and key == seen[-1]:
            continue
        short = len(key.split()) <= HEADER_WORDS and key[0].isalpha() and key[-1].isalpha()
        if short and len(seen) < HEADER_LINES and key in seen:
            continue
        seen.append(key)
        kept.append(line)
    return "\n".join(kept)


def text_from_pdf(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise IngestError("This PDF is password protected.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except IngestError:
        raise
    except (PyPdfError, ValueError, OSError, KeyError, TypeError):
        raise IngestError("This file could not be read as a PDF.") from None
    text = clean_text("\n\n".join(pages))
    if not text:
        raise IngestError("This PDF has no text layer (scanned image). Paste the text instead.")
    return text


def text_from_html(html: str) -> str:
    text = trafilatura.extract(html, include_comments=False, include_tables=True)
    text = clean_text(text or "")
    if not text:
        raise IngestError("No readable text was found on this page. Paste the text instead.")
    return text


def _resolve(host: str) -> list[str]:
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, None)})
    except socket.gaierror:
        raise IngestError("This address could not be found.") from None


def check_public_url(url: str, resolver: Callable[[str], list[str]] = _resolve) -> None:
    """Raise IngestError unless ``url`` is a plain public http(s) address."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise IngestError("Use a web address that starts with http:// or https://.")
    if parsed.username or parsed.password:
        raise IngestError("Addresses with a user name or password are not accepted.")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if port not in ALLOWED_PORTS:
        raise IngestError("Only the standard web ports are accepted.")
    for address in resolver(parsed.hostname):
        try:
            ok = ipaddress.ip_address(address.split("%")[0]).is_global
        except ValueError:
            ok = False
        if not ok:
            raise IngestError("Only public web addresses are accepted.")


def fetch_url_text(
    url: str,
    *,
    client: httpx.Client | None = None,
    resolver: Callable[[str], list[str]] = _resolve,
) -> tuple[str, str]:
    """Download a public page or PDF. Returns ``(text, final_url)``."""
    url = url.strip()
    owned = client is None
    client = client or httpx.Client(timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT})
    try:
        for _ in range(MAX_REDIRECTS + 1):
            check_public_url(url, resolver)
            try:
                with client.stream("GET", url, follow_redirects=False) as response:
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            raise IngestError("The page redirects to nowhere.")
                        url = urljoin(url, location)
                        continue
                    if response.status_code != 200:
                        raise IngestError(
                            f"The page answered with an error (HTTP {response.status_code}). "
                            "Paste the text instead."
                        )
                    body = _read_limited(response)
                    kind = response.headers.get("content-type", "").lower()
            except httpx.TimeoutException:
                raise IngestError("The page took too long to answer.") from None
            except httpx.HTTPError:
                raise IngestError("The page could not be downloaded.") from None
            if "pdf" in kind or body[:5] == b"%PDF-":
                return text_from_pdf(body), url
            if "html" in kind or "text" in kind or not kind:
                return text_from_html(body.decode(_charset(kind), errors="replace")), url
            raise IngestError("This kind of file is not supported. Use a web page or a PDF.")
        raise IngestError("The page redirects too many times.")
    finally:
        if owned:
            client.close()


def _read_limited(response: httpx.Response) -> bytes:
    chunks: list[bytes] = []
    size = 0
    for chunk in response.iter_bytes():
        size += len(chunk)
        if size > MAX_BYTES:
            raise IngestError("The page is too large (more than 3 MB).")
        chunks.append(chunk)
    return b"".join(chunks)


def _charset(content_type: str) -> str:
    match = re.search(r"charset=([\w-]+)", content_type)
    if match:
        try:
            "".encode(match.group(1))
            return match.group(1)
        except LookupError:
            pass
    return "utf-8"

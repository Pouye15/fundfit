"""Dates of a call, read by code from the requirement quotes (no model call).

A model finds the sentence; this module reads the date in it, counts the days left and writes
a calendar file. Nothing is guessed: a date needs a day, a month written in words (or an ISO
date) and a year, unless the sentence says it comes back every year. ``03/04/2027`` is not
read, because the day and the month cannot be told apart. English only.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel

from .schemas import Requirement

_NAMES = (
    "January February March April May June July August September October November December"
).split()
_SHORT = {name[:3]: i for i, name in enumerate(_NAMES, start=1)}
# Capitalised or upper case only: "may" and "march" in lower case are ordinary words.
_MONTH = (
    "(?P<month>"
    + "|".join([*_NAMES, *[n.upper() for n in _NAMES], r"(?:Sept|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep"
                r"|Oct|Nov|Dec)\.?"])
    + r")(?![A-Za-z])"
)  # fmt: skip
_DAY = r"\d{1,2}(?:st|nd|rd|th)?"
_YEAR = r"(?:,?\s+(?P<year>20\d\d))?"

RANGE = re.compile(
    rf"\b(?P<first>{_DAY})\s*(?:to|and|-|–)\s*(?P<last>{_DAY})\s+(?:of\s+)?{_MONTH}{_YEAR}"
)
DAY_MONTH = re.compile(rf"\b(?P<first>{_DAY})\s+(?:of\s+)?{_MONTH}{_YEAR}")
MONTH_DAY = re.compile(rf"\b{_MONTH}\s+(?P<first>{_DAY})\b{_YEAR}")
ISO = re.compile(r"\b(?P<year>20\d\d)-(?P<month>\d\d)-(?P<first>\d\d)\b")
YEARLY = re.compile(r"\b(?:every year|each year|annually)\b", re.I)


class DateFound(BaseModel):
    start: date
    end: date | None = None  # a range such as "from 10 to 21 May"
    recurring: bool = False  # the call says it comes back every year; year worked out here


class KeyDate(DateFound):
    requirement_id: str
    quote: str
    deadline: bool  # found in a date line of the call, not inside another requirement


def today() -> date:
    return date.today()


def _number(text: str) -> int:
    return int(re.sub(r"\D", "", text))


def _make(year: int | None, month: int, day: int, *, yearly: bool, now: date) -> date | None:
    try:
        if year is not None:
            return date(year, month, day)
        if not yearly:
            return None
        this_year = date(now.year, month, day)
        return this_year if this_year >= now else date(now.year + 1, month, day)
    except ValueError:  # 31 February
        return None


def dates_in(text: str, now: date) -> list[DateFound]:
    """Dates written in ``text``, in the order of the text."""
    yearly = bool(YEARLY.search(text))
    taken: list[tuple[int, int]] = []
    found: list[tuple[int, DateFound]] = []
    for pattern in (RANGE, DAY_MONTH, MONTH_DAY, ISO):
        for m in pattern.finditer(text):
            if any(m.start() < b and a < m.end() for a, b in taken):
                continue
            taken.append(m.span())
            raw = m.group("month")
            month = int(raw) if raw.isdigit() else _SHORT[raw[:3].title()]
            year = int(m.group("year")) if m.group("year") else None
            start = _make(year, month, _number(m.group("first")), yearly=yearly, now=now)
            end = None
            if pattern is RANGE and start is not None:
                end = _make(start.year, month, _number(m.group("last")), yearly=False, now=now)
                if end is None or end < start:
                    continue
            if start is not None:
                item = DateFound(start=start, end=end, recurring=year is None)
                found.append((m.start(), item))
    return [item for _, item in sorted(found, key=lambda pair: pair[0])]


def key_dates(requirements: Sequence[Requirement], now: date) -> list[KeyDate]:
    """Every date found in the quotes, earliest first."""
    out = [
        KeyDate(**d.model_dump(), requirement_id=r.id, quote=r.quote, deadline=r.informative)
        for r in requirements
        for d in dates_in(r.quote, now)
    ]
    return sorted(out, key=lambda k: k.start)


def long_date(day: date) -> str:
    return f"{day.day} {_NAMES[day.month - 1]} {day.year}"


def date_words(item: DateFound) -> str:
    text = long_date(item.start)
    if item.end:
        text += f" to {long_date(item.end)}"
    return text + (" (every year)" if item.recurring else "")


def days_label(start: date, end: date | None, now: date) -> str:
    days = (start - now).days
    if days < 0 and end is not None and end >= now:
        return "going on now"
    if days < 0:
        return f"passed {-days} day{'s' if days < -1 else ''} ago"
    return {0: "today", 1: "tomorrow"}.get(days, f"in {days} days")


def _escape(text: str) -> str:
    text = " ".join(text.split())
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")


def _fold(line: str) -> str:
    """Lines of a calendar file hold at most 75 bytes; the next ones start with a space."""
    parts, current = [], ""
    for char in line:
        if len((current + char).encode()) > 75:
            parts.append(current)
            current = " "
        current += char
    return "\r\n".join([*parts, current])


def to_ics(dates: Sequence[KeyDate], call_name: str, *, now: datetime | None = None) -> str:
    """One all-day event per date (RFC 5545). The hour, if any, stays in the quote."""
    stamp = (now or datetime.now(UTC)).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//FundFit//EN", "CALSCALE:GREGORIAN"]
    for k in dates:
        last = k.end or k.start
        uid = hashlib.sha256(f"{call_name}|{k.requirement_id}|{k.start}".encode()).hexdigest()
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid[:32]}@fundfit",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{k.start:%Y%m%d}",
            f"DTEND;VALUE=DATE:{last + timedelta(days=1):%Y%m%d}",  # the end day is excluded
            f"SUMMARY:{_escape(f'{call_name}: {k.quote}')}",
            f"DESCRIPTION:{_escape(f'{k.requirement_id}, quote from the call: {k.quote}')}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(_fold(line) + "\r\n" for line in lines)


__all__ = [
    "DateFound",
    "KeyDate",
    "date_words",
    "dates_in",
    "days_label",
    "key_dates",
    "long_date",
    "to_ics",
    "today",
]

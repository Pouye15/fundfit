"""Dates of a call are read by code from the quotes: days left and a calendar file."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from fundfit.dates import dates_in, days_label, key_dates, to_ics
from fundfit.schemas import Requirement

TODAY = date(2026, 12, 14)


@pytest.mark.parametrize(
    ("text", "start", "end"),
    [
        ("Applications close on 28 February 2027 at 23:59 GMT.", date(2027, 2, 28), None),
        ("The form opens on February 4, 2027.", date(2027, 2, 4), None),
        ("Updated deadline: 23rd January 2027", date(2027, 1, 23), None),
        ("Send your file by Mar 5 2027.", date(2027, 3, 5), None),
        ("Deadline: 2027-04-30.", date(2027, 4, 30), None),
        ("Bootcamp from 10 to 21 May 2027.", date(2027, 5, 10), date(2027, 5, 21)),
        ("Interviews between 6 and 17 April 2027.", date(2027, 4, 6), date(2027, 4, 17)),
    ],
)
def test_one_date_or_range_is_read(text, start, end):
    [found] = dates_in(text, TODAY)
    assert (found.start, found.end, found.recurring) == (start, end, False)


@pytest.mark.parametrize(
    "text",
    [
        "Teams of 3 may apply.",
        "Up to 10 startups march on.",
        "Grants are paid in June 2027.",
        "Send the form before 03/04/2027.",  # day or month first: not guessed
        "Applications close on 28 February.",  # no year and not yearly: not guessed
        "Applications close on 31 February 2027.",
        "Companies younger than 5 years with 20 employees.",
    ],
)
def test_nothing_is_guessed(text):
    assert dates_in(text, TODAY) == []


def test_a_yearly_date_without_year_gives_the_next_one():
    text = "Every year, the portal opens on the 1st of January till the 1st of March."
    found = dates_in(text, TODAY)
    assert [d.start for d in found] == [date(2027, 1, 1), date(2027, 3, 1)]
    assert all(d.recurring for d in found)


def test_days_left_words():
    assert days_label(date(2026, 12, 14), None, TODAY) == "today"
    assert days_label(date(2026, 12, 15), None, TODAY) == "tomorrow"
    assert days_label(date(2026, 12, 24), None, TODAY) == "in 10 days"
    assert days_label(date(2026, 12, 4), None, TODAY) == "passed 10 days ago"
    assert days_label(date(2026, 12, 13), None, TODAY) == "passed 1 day ago"
    assert days_label(date(2026, 12, 10), date(2026, 12, 20), TODAY) == "going on now"


def req(i, quote, kind="deadline"):
    return Requirement(
        id=f"R{i}",
        kind=kind,
        text=quote,
        quote=quote,
        start=0,
        end=1,
        found_by=["a:m"],
        confidence="high",
    )


def test_key_dates_are_sorted_and_keep_their_requirement():
    reqs = [
        req(1, "Interviews between 6 and 17 April 2027."),
        req(2, "Applications close on 28 February 2027."),
        req(3, "Attend the bootcamp from 10 to 21 May 2027.", "eligibility"),
        req(4, "A pitch deck.", "document"),
    ]
    found = key_dates(reqs, TODAY)
    assert [(k.requirement_id, k.start, k.deadline) for k in found] == [
        ("R2", date(2027, 2, 28), True),
        ("R1", date(2027, 4, 6), True),
        ("R3", date(2027, 5, 10), False),
    ]


def test_calendar_file_has_one_all_day_event_per_date():
    reqs = [
        req(1, "Applications close, without fail; on 28 February 2027 at 23:59 GMT."),
        req(2, "Interviews between 6 and 17 April 2027."),
    ]
    ics = to_ics(key_dates(reqs, TODAY), "Demo call", now=datetime(2026, 12, 14, 8, tzinfo=UTC))
    lines = ics.split("\r\n")
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-2] == "END:VCALENDAR" and lines[-1] == ""
    assert ics.count("BEGIN:VEVENT") == 2
    assert "DTSTART;VALUE=DATE:20270228" in lines and "DTEND;VALUE=DATE:20270301" in lines
    assert "DTSTART;VALUE=DATE:20270406" in lines and "DTEND;VALUE=DATE:20270418" in lines
    assert "DTSTAMP:20261214T080000Z" in lines
    assert all(len(line.encode()) <= 75 for line in lines)  # long lines are folded
    unfolded = ics.replace("\r\n ", "")
    assert "Applications close\\, without fail\; on 28 February 2027" in unfolded

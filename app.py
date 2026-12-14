"""FundFit: check a funding call against a founder's facts, then draft answers from those facts.

Step-by-step wizard. The human decides at two checkpoints (apply or not; validate each answer).
"""

from __future__ import annotations

import html
import logging
import os
import uuid
from pathlib import Path

import streamlit as st

from fundfit import dates
from fundfit.export import render_markdown
from fundfit.graph import MAX_CALL_CHARS, FundFitRun, Snapshot
from fundfit.ingest import IngestError, clean_text, fetch_url_text, text_from_pdf
from fundfit.injection import find_instructions
from fundfit.providers.errors import AllProvidersFailed, ProviderError, quota_used_up
from fundfit.providers.registry import KEY_ENV, session_budget
from fundfit.readiness import answers_to_facts, missing_facts
from fundfit.sample_mode import (
    list_founders,
    list_precomputed,
    load_founder,
    load_precomputed,
)
from fundfit.schemas import Decision, Draft, FounderProfile, Requirement, Verdict
from fundfit.trace import Trace
from fundfit.ui import theme
from fundfit.ui_helpers import (
    BANNER,
    STEPS,
    facts_from_text,
    facts_to_text,
    friendly_error,
    highlight_html,
    insight_text,
    md_escape,
    merge_env,
    requirement_badges,
    status_badge,
    trace_table,
)
from fundfit.wiring import NoProviderError, deps_from_env, offline_deps

TRACE_DIR = Path("traces")
LOG = logging.getLogger("fundfit")
MAX_PDF_BYTES = 5_000_000

st.set_page_config(page_title="FundFit", layout="wide")


@st.cache_resource
def shared_limiters() -> dict:
    """One rate limiter per provider for every visitor of this server (one free quota)."""
    return {}


def server_env() -> dict[str, str]:
    """Settings of this server: environment variables, then the host's secrets (if any)."""
    try:
        secrets = dict(st.secrets)
    except Exception:  # no secrets file: Streamlit raises its own error types
        secrets = {}
    return merge_env(os.environ, secrets)


# ----------------------------------------------------------------------------- state


def init_state() -> None:
    ss = st.session_state
    ss.setdefault("step", 1)
    ss.setdefault("view", "app")
    ss.setdefault("call_text", "")
    ss.setdefault("call_url", "")
    ss.setdefault("call_name", "My funding call")
    ss.setdefault("run", None)
    ss.setdefault("snap", None)
    ss.setdefault("trace", None)
    ss.setdefault("sample", None)
    ss.setdefault("notice", None)
    ss.setdefault("budget", None)  # model calls left for this visitor, kept across "Start over"


def reset_session() -> None:
    kept = ("own_provider", "own_key", "budget")
    keep = {k: st.session_state[k] for k in kept if k in st.session_state}
    st.session_state.clear()
    st.session_state.update(keep)


def goto(step: int) -> None:
    st.session_state.step = step
    st.rerun()


def values() -> dict:
    snap: Snapshot = st.session_state.snap
    return snap.values


def show_error(exc: BaseException) -> None:
    st.error(friendly_error(exc))


# ----------------------------------------------------------------------------- sidebar


def render_sidebar() -> None:
    ss = st.session_state
    with st.sidebar:
        st.html('<div class="ff-brand">Fund<span>Fit</span></div>')
        st.html(theme.steps_nav(STEPS, ss.step, trace_open=ss.view == "trace"))
        if ss.view == "trace":
            if st.button("Back to the application", key="close_trace"):
                ss.view = "app"
                st.rerun()
        elif st.button("Trace", key="open_trace"):
            ss.view = "trace"
            st.rerun()
        with st.expander("Use your own free API key (optional)"):
            st.caption(
                "Kept in this browser session's memory only. It is never saved or logged, "
                "and only sent to the provider you choose."
            )
            st.selectbox("Provider", list(KEY_ENV), key="own_provider")
            st.text_input("Key", type="password", key="own_key")
        if st.button("Start over", key="start_over"):
            reset_session()
            st.rerun()
        st.html(f'<div class="ff-warn"><b>⚠ Warning</b><br>{html.escape(BANNER)}</div>')


def render_topbar() -> None:
    ss = st.session_state
    with st.container(key="topbar"):
        left, middle, right = st.columns([3, 2, 3], vertical_alignment="center")
        title = "Trace" if ss.view == "trace" else f"{ss.step}. {STEPS[ss.step - 1]}"
        left.html(f'<div class="ff-title">{html.escape(title)}</div>')
        middle.toggle("Sample mode", key="sample_toggle", help="Use a precomputed example.")
        if ss.sample:
            counter = "Sample: <b>0</b> calls, <b>0</b> tokens"
        elif ss.trace is not None:
            c = ss.trace.summary()
            counter = f"Calls <b>{c['calls']}</b> · Tokens <b>{c['total_tokens']:,}</b>"
        else:
            counter = "Calls <b>0</b> · Tokens <b>0</b>"
        right.html(f'<div class="ff-counter">{counter}</div>')


def render_sample_panel() -> None:
    """Shown when the Sample mode switch is on and no example is loaded yet."""
    ss = st.session_state
    if ss.sample or not ss.get("sample_toggle"):
        return
    with st.container(key="card_sample"):
        st.markdown("**Sample mode**")
        st.caption(
            "Loads a result computed ahead of time with real models. No model is called now, "
            "and you still make both decisions yourself."
        )
        pairs = list_precomputed()
        if not pairs:
            st.html(theme.card_note("No example stored", "Run `make precompute` to create some."))
            return
        pair = st.selectbox(
            "Example",
            pairs,
            format_func=lambda p: f"{p[0].replace('_', ' ')} × {p[1].replace('_', ' ')}",
            key="sample_choice",
        )
        st.button(
            "Load the precomputed example", key="load_sample", on_click=load_sample, args=pair
        )


def load_sample(call: str, founder: str) -> None:
    """Button callback: runs before the next script run, so it may set any state."""
    payload = load_precomputed(call, founder)
    if payload is None:
        st.session_state.notice = "This example is not available."
        return
    reset_session()
    trace = Trace()
    run = FundFitRun(offline_deps(trace))
    snap = run.seed(payload["values"])
    st.session_state.update(
        run=run,
        snap=snap,
        trace=trace,
        call_text=payload["values"]["call_text"],
        call_name=payload["values"].get("call_name", call),
        call_url=payload["values"].get("call_url", ""),
        sample={"generated": payload["generated"], "models": payload["models"]},
        sample_toggle=True,
        step=3,
        view="app",
    )


# ----------------------------------------------------------------------------- step 1


def try_example_box() -> None:
    """First screen: what FundFit does, and the fastest way to see it (no key, no model call)."""
    pairs = list_precomputed()
    if st.session_state.sample or not pairs:
        return
    st.markdown(
        "**FundFit reads a funding call, shows each requirement with its exact quote, compares "
        "it with a founder's facts, and drafts answers from those facts only. You decide.**"
    )
    st.button(
        "Try an example (fictional call and founder, no key, about 10 seconds)",
        key="try_example",
        type="primary",
        on_click=load_sample,
        args=pairs[0],
    )
    st.caption("Or bring your own call below.")


def step_call() -> None:
    ss = st.session_state
    try_example_box()
    mode = st.radio(
        "How do you give the call?",
        ["Paste the text", "Upload a PDF", "Web address"],
        horizontal=True,
        key="call_mode",
    )
    if mode == "Paste the text":
        ss.call_text = clean_text(st.text_area("Text of the call", height=280, key="call_paste"))
        ss.call_url = ""
    elif mode == "Upload a PDF":
        up = st.file_uploader("PDF of the call", type=["pdf"], key="call_pdf")
        if up is not None:
            if up.size > MAX_PDF_BYTES:
                st.error("This PDF is larger than 5 MB.")
            else:
                try:
                    ss.call_text = text_from_pdf(up.getvalue())
                    ss.call_url = ""
                except IngestError as exc:
                    st.error(str(exc))
    else:
        url = st.text_input("Public web address of the call", key="call_address")
        if st.button("Read this page", key="read_url", disabled=not url.strip()):
            with st.spinner("Reading the page..."):
                try:
                    ss.call_text, ss.call_url = fetch_url_text(url)
                except IngestError as exc:
                    st.error(str(exc))
    st.text_input("Name of the call", key="call_name")

    text = ss.call_text
    if text:
        st.caption(f"{len(text):,} characters read.")
        with st.expander("Preview of the text"):
            st.text(text[:1500] + ("..." if len(text) > 1500 else ""))
    too_long = len(text) > MAX_CALL_CHARS
    if too_long:
        st.error(
            f"This call is too long ({len(text):,} characters). The limit is {MAX_CALL_CHARS:,}."
        )
    if st.button("Continue", key="to_facts", disabled=not text.strip() or too_long):
        goto(2)


# ----------------------------------------------------------------------------- step 2


def load_example_into_form() -> None:
    fill_form(load_founder(st.session_state.example_founder))


def fill_form(p: FounderProfile, facts: str | None = None) -> None:
    ss = st.session_state
    ss.f_country = p.country or ""
    ss.f_legal = p.legal_status or ""
    ss.f_age = p.company_age_months
    ss.f_sector = p.sector or ""
    ss.f_stage = p.stage or ""
    ss.f_team = p.team_size
    ss.f_facts = facts_to_text(p.facts) if facts is None else facts


def profile_from_form() -> FounderProfile:
    ss = st.session_state
    return FounderProfile(
        country=ss.get("f_country") or None,
        legal_status=ss.get("f_legal") or None,
        company_age_months=ss.get("f_age"),
        sector=ss.get("f_sector") or None,
        stage=ss.get("f_stage") or None,
        team_size=ss.get("f_team"),
        facts=facts_from_text(ss.get("f_facts", "")),
    )


def step_facts() -> None:
    st.caption(
        "Drafts can use only what you write here. Use invented or demo data: "
        "the free AI providers may keep what they receive."
    )
    col_a, col_b = st.columns([3, 1])
    with col_a:
        st.selectbox(
            "Fictional example founder",
            list_founders(),
            key="example_founder",
            format_func=lambda n: n.replace("_", " "),
        )
    with col_b:
        st.write("")
        st.write("")
        st.button("Load this example", key="load_founder", on_click=load_example_into_form)

    left, right = st.columns(2)
    with left:
        st.text_input("Country", key="f_country")
        st.text_input("Legal status", key="f_legal")
        st.number_input("Company age (months)", min_value=0, step=1, value=None, key="f_age")
        st.text_input("Sector", key="f_sector")
        st.text_input("Stage", key="f_stage")
        st.number_input("Team size", min_value=0, step=1, value=None, key="f_team")
    with right:
        st.text_area(
            "Facts, one per line",
            height=330,
            key="f_facts",
            help="Each line becomes a numbered fact (F1, F2...). Answers cite these numbers.",
        )

    st.caption(
        "A live analysis takes about 1 to 5 minutes on free models, mostly waiting for their "
        "rate limits. The examples in Sample mode are instant."
    )
    if st.button("Analyse the call", key="analyse", type="primary"):
        analyse()


PROGRESS = {
    "ingest": "Call text read.",
    "extract": "Both readings are done.",
    "merge": "Every quote was checked against the text of the call.",
    "match": "Requirements compared with your facts.",
}


def open_examples() -> None:
    st.session_state.sample_toggle = True


def analyse() -> None:
    ss = st.session_state
    profile = profile_from_form()
    if not profile.fact_table():
        st.error("Give at least one fact or field, so there is something to compare.")
        return
    own_provider, own_key = ss.get("own_provider"), (ss.get("own_key") or "").strip()
    env = server_env()
    if ss.budget is None:
        ss.budget = session_budget(env)
    own = frozenset()
    if own_key:
        env[KEY_ENV[own_provider]] = own_key
        own = frozenset({own_provider})
    trace = Trace(TRACE_DIR / f"run-{uuid.uuid4().hex[:8]}.jsonl")
    error: BaseException | None = None
    snap = run = None
    with st.status("Analysing the call", expanded=True) as status:
        try:
            st.write("Preparing the models...")
            deps = deps_from_env(
                env,
                trace,
                shared_limiters=shared_limiters(),
                own_key_providers=own,
                budget=ss.budget,
            )
            run = FundFitRun(deps)
            st.write("Two models are reading the call. This is the longest step...")
            snap = run.start(
                call_text=ss.call_text,
                profile=profile,
                call_name=ss.call_name,
                call_url=ss.call_url,
                on_step=lambda name: st.write(PROGRESS[name]) if name in PROGRESS else None,
            )
            status.update(label="Analysis complete", state="complete", expanded=False)
        except NoProviderError:
            status.update(label="No AI provider is available", state="error")
            error = NoProviderError()
        except (ProviderError, ValueError) as exc:
            status.update(label="The analysis failed", state="error")
            error = exc
        except Exception as exc:  # never show a stack trace to a visitor
            LOG.exception("analysis failed")
            status.update(label="The analysis failed", state="error")
            error = exc
    if isinstance(error, NoProviderError):
        st.error(
            "No AI provider key is configured on this server. Add your own free key in the "
            "sidebar, or use the sample mode."
        )
        return
    if error is not None:
        show_error(error)
        if quota_used_up(error) or isinstance(error, AllProvidersFailed):
            st.button("Open the examples instead", key="open_examples", on_click=open_examples)
        return
    ss.update(run=run, snap=snap, trace=trace, sample=None, step=3)
    st.rerun()


# ----------------------------------------------------------------------------- step 3


def esc(text: str) -> str:
    """Escape for use inside HTML, on one line (a blank line would end an HTML block)."""
    return html.escape(" ".join(str(text).split()))


def render_metrics(v: dict) -> None:
    reqs = [Requirement.model_validate(r) for r in v["requirements"]]
    rejected = v.get("rejected", [])
    unknown = sum(x["status"] == "unknown" for x in v.get("verdicts", []))
    compared = sum(not r.informative for r in reqs)
    agreed = sum(r.confidence == "high" for r in reqs)
    st.html(
        theme.metric_cards(
            [
                ("Requirements found", len(reqs), f"{compared} compared with your facts"),
                ("Agreed by both models", agreed, f"{len(reqs) - agreed} found by one model"),
                (
                    "Quotes verified",
                    len(reqs),
                    f"found word for word in the call; {len(rejected)} not found, dropped",
                ),
                ("Unknown verdicts", unknown, f"of {compared} compared"),
            ]
        )
    )


def render_insight(v: dict) -> None:
    st.html(
        '<div class="ff-insight"><div class="ff-insight-title">Summary (counts only)</div>'
        f"<div>{esc(insight_text(v))}</div>"
        '<div class="ff-metric-hint">Written by code from the numbers above. '
        "It gives no advice: the decision is yours.</div></div>"
    )


def requirement_card(r: Requirement, extra: str = "") -> None:
    with st.container(key=f"card_req_{r.id}"):
        st.html(
            f"<div><b>{esc(r.id)}</b> &nbsp; {requirement_badges(r)}{extra}"
            f'<div class="ff-quote">{esc(r.quote)}</div>'
            f'<div class="ff-metric-hint">In short: {esc(r.text)} · found by '
            f"{esc(', '.join(r.found_by))}</div></div>"
        )


INSTRUCTION = "looks like an instruction to an AI"


def render_suspicious(call_text: str) -> None:
    """Sentences of the call that speak to an AI: shown, never used (found by code)."""
    found = find_instructions(call_text)
    if not found:
        return
    with st.container(key="card_suspicious"):
        st.html(
            theme.card_note(
                f"{len(found)} sentence(s) of this call look like instructions to an AI",
                "FundFit never uses them as requirements and never follows them. A real call "
                "rarely speaks to an AI: read them and check the source of the call.",
                "unknown",
            )
        )
        for x in found:
            st.markdown(f"- “{md_escape(x.sentence)}” ({x.reason})")


def step_requirements() -> None:
    v = values()
    reqs = [Requirement.model_validate(r) for r in v["requirements"]]
    rejected = [r for r in v.get("rejected", []) if not r["reason"].startswith(INSTRUCTION)]
    render_metrics(v)
    render_insight(v)
    for w in v.get("extraction", {}).get("warnings", []):
        if "look like instructions to an AI" not in w:  # shown by render_suspicious
            st.warning(w)
    render_suspicious(st.session_state.call_text)
    if not reqs:
        st.html(
            theme.card_note(
                "No requirement found",
                "The models found no requirement with a quote that exists in the text. "
                "Check that the text is the full call, then try again.",
                "unknown",
            )
        )
    else:
        left, right = st.columns([3, 2])
        with left:
            st.markdown("**The call, with each requirement highlighted**")
            st.caption(
                "Purple: two models agree. Amber, dashed: found by one model, please confirm. "
                "Dotted underline: a preference, not a knockout. Each quote ends with its number."
            )
            with st.container(height=640, border=True, key="card_calltext"):
                st.html(highlight_html(st.session_state.call_text, reqs))
        with right:
            st.markdown("**The requirements**")
            with st.container(height=640, border=False, key="list_requirements"):
                for r in reqs:
                    requirement_card(r)
    if rejected:
        with st.expander(f"Quotes that could not be found in the call ({len(rejected)})"):
            st.caption(
                "A model proposed these, but its quote is not in the text. They are dropped "
                "and never shown as requirements."
            )
            for r in rejected:
                st.markdown(f"- “{md_escape(r['quote'])}” ({', '.join(r['found_by'])})")
    if st.button("Continue to eligibility", key="to_eligibility", type="primary"):
        goto(4)


# ----------------------------------------------------------------------------- step 4


def item_card(item: dict, facts: dict) -> None:
    vd = item["verdict"]
    req = Requirement.model_validate(item["requirement"])
    chips = "".join(theme.chip(fid, facts.get(fid, "")) for fid in vd["fact_ids"])
    cited = "".join(
        f'<div class="ff-metric-hint">{esc(fid)}: {esc(facts.get(fid, ""))}</div>'
        for fid in vd["fact_ids"]
    )
    why = f"<div>Why: {esc(vd['reason'])}</div>" if vd["reason"] else ""
    forced = (
        '<div class="ff-metric-hint">Set to unknown by a rule: the model cited no valid fact.</div>'
        if vd["forced"]
        else ""
    )
    with st.container(key=f"card_item_{req.id}"):
        st.html(
            f"<div><b>{esc(req.id)}</b> &nbsp; {status_badge(vd['status'])} "
            f"{requirement_badges(req)}"
            f'<div class="ff-quote">{esc(req.quote)}</div>'
            f'<div class="ff-metric-hint">In short: {esc(req.text)}</div>{why}{forced}'
            f"<div>{chips}</div>{cited}</div>"
        )


def step_eligibility() -> None:
    ss = st.session_state
    snap: Snapshot = ss.snap
    v = snap.values
    render_metrics(v)
    render_insight(v)
    if snap.pending is None or snap.pending.get("checkpoint") != 1:
        st.info("This step is finished.")
        if st.button("Continue", key="after_c1"):
            goto(5 if v.get("drafts") and v.get("status") != "stopped" else 6)
        return
    pending = snap.pending
    facts = {f.id: f.text for f in FounderProfile.model_validate(v["profile"]).fact_table()}
    items = pending["items"]
    knock = [i for i in items if i["requirement"]["kind"] == "knockout"]
    other = [i for i in items if i["requirement"]["kind"] != "knockout"]

    st.markdown(f"### Knockout requirements ({len(knock)})")
    st.caption("A knockout excludes an applicant who does not meet it. Shown first.")
    for item in knock:
        item_card(item, facts)
    if not knock:
        st.html(theme.card_note("No knockout found", "No requirement is marked as a knockout."))
    st.markdown(f"### Other requirements ({len(other)})")
    for item in other:
        item_card(item, facts)
    if not other:
        st.html(theme.card_note("Nothing else to compare", "All compared requirements are above."))
    render_key_dates(v, pending.get("informative", []))
    for w in v.get("match_warnings", []):
        st.warning(w)
    render_missing_facts(v)

    with st.container(key="card_decision"):
        st.markdown("### Checkpoint 1: your decision")
        st.write("The agent never decides this. You do.")
        choice = st.radio("Do you apply?", ["Apply", "Do not apply"], index=None, key="c1_choice")
        note = st.text_input("A short reason (required)", key="c1_note")
        left, right = st.columns(2)
        with left:
            if st.button("Confirm my decision", key="c1_submit", type="primary"):
                if choice is None or len(note.strip()) < 3:
                    st.error("Choose Apply or Do not apply, and write a short reason.")
                else:
                    answer = {
                        "choice": "apply" if choice == "Apply" else "do_not_apply",
                        "note": note,
                    }
                    resume_run(answer, next_step=5 if choice == "Apply" else 6)
        with right:
            if st.button("Change my facts and analyse again", key="back_to_facts"):
                ss.update(run=None, snap=None, step=2)
                st.rerun()


def render_key_dates(v: dict, informative: list[dict]) -> None:
    """Date lines of the call, with the days left counted by code, and a calendar file."""
    now = dates.today()
    found = dates.key_dates([Requirement.model_validate(r) for r in v["requirements"]], now)
    if not informative and not found:
        return
    st.markdown("### Key dates (informative)")
    st.caption(
        "Shown for your information. They are not compared with your facts. Days left are "
        "counted by code from today: check the hour and the time zone in the quote."
    )

    def when(k) -> str:
        label = dates.days_label(k.start, k.end, now)
        return f"<div><b>{esc(dates.date_words(k))}</b> · {esc(label)}</div>"

    for r in informative:
        with st.container(key=f"card_info_{r['id']}"):
            lines = "".join(when(k) for k in found if k.requirement_id == r["id"])
            st.html(f"<div>{theme.badge('informative')} {esc(r['quote'])}</div>{lines}")
    others = [k for k in found if not k.deadline]
    if others:
        with st.container(key="card_other_dates"):
            st.html(
                "<div>Dates written inside other requirements:</div>"
                + "".join(f"{when(k)}<div>in {esc(k.requirement_id)}</div>" for k in others)
            )
    upcoming = [k for k in found if (k.end or k.start) >= now]
    if upcoming:
        st.download_button(
            "Add the coming dates to my calendar (.ics)",
            dates.to_ics(upcoming, v.get("call_name", "Funding call")),
            file_name="fundfit_dates.ics",
            mime="text/calendar",
            key="download_ics",
        )


def render_missing_facts(v: dict) -> None:
    """Each unknown verdict as the question the founder can answer (no model call)."""
    reqs = [Requirement.model_validate(r) for r in v["requirements"]]
    verdicts = [Verdict.model_validate(x) for x in v.get("verdicts", [])]
    questions = missing_facts(reqs, verdicts)
    if not questions:
        return
    box = st.expander(f"Facts to add ({len(questions)})", expanded=len(questions) <= 5)
    box.caption(
        "FundFit could not decide these: a fact is missing. Answer the ones you can. Your "
        "answers become new facts, then you analyse again (that needs a key, even after an "
        "example)."
    )
    for m in questions:
        with box.container(key=f"card_missing_{m.requirement_id}"):
            tag = " · knockout" if m.knockout else (" · preference" if m.soft else "")
            st.html(
                f"<div><b>{esc(m.requirement_id)}</b>{esc(tag)}"
                f'<div class="ff-quote">{esc(m.quote)}</div><div>{esc(m.question)}</div></div>'
            )
            st.text_input(
                f"Your answer for {m.requirement_id} (optional)", key=f"mf_{m.requirement_id}"
            )
    if box.button("Add my answers to my facts", key="add_answers"):
        add_answers_to_facts(v, [m.requirement_id for m in questions])


def add_answers_to_facts(v: dict, ids: list[str]) -> None:
    """Put the answers in the facts form (step 2), next to the facts already used."""
    ss = st.session_state
    profile = FounderProfile.model_validate(v["profile"])
    answers = [ss.get(f"mf_{rid}", "") for rid in ids]
    if not any(a.strip() for a in answers):
        st.error("Write at least one answer first.")
        return
    fill_form(profile, answers_to_facts(facts_to_text(profile.facts), answers))
    ss.update(run=None, snap=None, sample=None, step=2)
    st.rerun()


def resume_run(answer, next_step: int) -> None:
    ss = st.session_state
    try:
        with st.spinner("Working..."):
            ss.snap = ss.run.resume(answer)
    except (ProviderError, ValueError) as exc:
        show_error(exc)
        return
    except Exception as exc:  # never show a stack trace to a visitor
        LOG.exception("resume failed")
        show_error(exc)
        return
    goto(next_step)


# ----------------------------------------------------------------------------- step 5


ACTIONS = {"Approve": "approve", "Edit": "edit", "Reject": "reject"}


def step_drafts() -> None:
    snap: Snapshot = st.session_state.snap
    if snap.pending is None or snap.pending.get("checkpoint") != 2:
        goto(6)
        return
    v = snap.values
    render_metrics(v)
    render_insight(v)
    profile = FounderProfile.model_validate(v["profile"])
    facts = {f.id: f.text for f in profile.fact_table()}
    drafts = [Draft.model_validate(d) for d in snap.pending["drafts"]]
    for w in v.get("draft_warnings", []):
        st.warning(w)
    st.caption(
        "Each sentence lists the facts it relies on (chips). Sentences flagged as unsupported "
        "are not backed by those facts: they are left out of the export unless you edit them. "
        "[MISSING: ...] marks information you still need to provide."
    )
    if not drafts:
        st.html(theme.card_note("No draft", "No answer was drafted for this call."))

    for i, d in enumerate(drafts):
        with st.container(key=f"card_draft_{i}"):
            st.markdown(f"**{i + 1}. {md_escape(d.question)}**")
            for s in d.sentences:
                chips = "".join(theme.chip(fid, facts.get(fid, "")) for fid in s.fact_ids)
                chips = chips or '<span class="ff-metric-hint">no fact cited</span>'
                if s.unsupported:
                    issues = "".join(f"<li>{esc(x)}</li>" for x in s.issues)
                    body = (
                        f'<div class="ff-unsupported">{theme.badge("unsupported")} '
                        f"{esc(s.text)}<ul>{issues}</ul><div>{chips}</div></div>"
                    )
                elif s.is_gap:
                    body = (
                        f'<div class="ff-gap">{theme.badge("unknown", "Missing information")} '
                        f"{esc(s.text)}<div>{chips}</div></div>"
                    )
                else:
                    body = f"<div>{esc(s.text)}<div>{chips}</div></div>"
                st.html(body)
            used = sorted({f for s in d.sentences for f in s.fact_ids if f in facts})
            if used:
                with st.expander("Facts used in this answer"):
                    for fid in used:
                        st.markdown(f"`{fid}` {md_escape(facts[fid])}")
            action = st.radio(
                "Checkpoint 2: your decision on this answer",
                list(ACTIONS),
                index=None,
                horizontal=True,
                key=f"d{i}_action",
            )
            if action == "Edit":
                for j, s in enumerate(d.sentences):
                    st.text_area(f"Sentence {j + 1}", value=s.text, key=f"d{i}_s{j}_text")
                    st.multiselect(
                        f"Facts sentence {j + 1} relies on",
                        list(facts),
                        default=[f for f in s.fact_ids if f in facts],
                        format_func=lambda fid: f"{fid}: {facts[fid][:70]}",
                        key=f"d{i}_s{j}_ids",
                    )
            st.text_input("Note (optional)", key=f"d{i}_note")

    if st.button("Finish my review", key="c2_submit", type="primary"):
        answers = collect_answers(drafts)
        if answers is not None:
            resume_run(answers, next_step=6)


def collect_answers(drafts: list[Draft]) -> list[dict] | None:
    ss = st.session_state
    answers = []
    for i, d in enumerate(drafts):
        label = ss.get(f"d{i}_action")
        if label is None:
            st.error(f"Choose Approve, Edit or Reject for answer {i + 1}. Nothing is automatic.")
            return None
        item = {"index": i, "action": ACTIONS[label], "note": ss.get(f"d{i}_note", "")}
        if label == "Edit":
            sentences = []
            for j in range(len(d.sentences)):
                text = (ss.get(f"d{i}_s{j}_text") or "").strip()
                if text:  # an emptied sentence is removed
                    sentences.append({"text": text, "fact_ids": ss.get(f"d{i}_s{j}_ids", [])})
            if not sentences:
                st.error(f"Answer {i + 1} has no sentence left. Reject it instead.")
                return None
            item["sentences"] = sentences
        answers.append(item)
    return answers


# ----------------------------------------------------------------------------- step 6


def stopped_markdown(v: dict) -> str:
    """The export after "do not apply": requirements, checklist and decisions, no answer."""
    return render_markdown(
        call_name=v.get("call_name", ""),
        call_url=v.get("call_url", ""),
        requirements=[Requirement.model_validate(r) for r in v.get("requirements", [])],
        verdicts=[Verdict.model_validate(x) for x in v.get("verdicts", [])],
        drafts=[],
        decisions=[Decision.model_validate(d) for d in v.get("decisions", [])],
    )


def step_export() -> None:
    ss = st.session_state
    v = values()
    if v.get("requirements"):
        render_metrics(v)
        render_insight(v)
    if v.get("status") == "stopped":
        st.html(
            theme.card_note(
                "You decided not to apply",
                "No answer was drafted. Your decision is logged below.",
            )
        )
        st.download_button(
            "Download the checklist and decision log (Markdown)",
            stopped_markdown(v),
            file_name="fundfit_checklist.md",
            mime="text/markdown",
            key="download_stopped",
        )
    elif v.get("export_markdown"):
        md = v["export_markdown"]
        st.download_button(
            "Download the answers (Markdown)",
            md,
            file_name="fundfit_answers.md",
            mime="text/markdown",
            key="download",
            type="primary",
        )
        with st.container(key="card_export"):
            st.markdown(md)
    st.markdown("**Decision log**")
    rows = [
        {
            "Time (UTC)": d["timestamp"][:19].replace("T", " "),
            "Checkpoint": d["checkpoint"],
            "About": d["subject"],
            "Choice": d["choice"],
            "Note": d["note"],
        }
        for d in v.get("decisions", [])
    ]
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.html(theme.card_note("No decision yet", "Your decisions will be listed here."))
    if ss.sample:
        st.caption("Sample mode: no model was called in this session.")


# ----------------------------------------------------------------------------- trace view


def render_trace() -> None:
    ss = st.session_state
    trace: Trace | None = ss.trace
    if ss.sample:
        st.info("Sample mode: the results were precomputed, so this session made no model call.")
    if trace is None or not trace.events:
        st.html(
            theme.card_note(
                "Nothing to show yet",
                "Steps and model calls appear here as they happen.",
            )
        )
        return
    s = trace.summary()
    st.html(
        theme.metric_cards(
            [
                ("Model calls", s["calls"], "failed calls included"),
                ("Prompt tokens", f"{s['prompt_tokens']:,}", "sent to the models"),
                ("Completion tokens", f"{s['completion_tokens']:,}", "written by the models"),
                ("Cache hits", s["cache_hits"], f"{s['errors']} errors"),
            ]
        )
    )
    st.dataframe(trace_table(trace.events), hide_index=True, width="stretch")
    st.caption(
        "The trace holds metadata only (step, provider, model, time, tokens). "
        "It never stores prompts, answers or your facts."
    )


# ----------------------------------------------------------------------------- accessibility

# Scrolling boxes a keyboard user must be able to reach (Tab, then arrow keys), with a name.
SCROLL_REGIONS = {
    "card_calltext": "Text of the call, with requirements highlighted",
    "list_requirements": "List of requirements",
}


def accessibility_fixes() -> None:
    """Small fixes found by an automated scan, with the existing colour tokens only: captions
    get the secondary text colour at full opacity, and fixed-height boxes become focusable."""
    css = (
        '[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p '
        f"{{ color:{theme.TEXT_2} !important; opacity:1 !important; }}"
    )
    fix = "".join(
        f'document.querySelectorAll(".st-key-{key}:not([tabindex])").forEach(function (el) {{'
        f'el.setAttribute("tabindex", "0"); el.setAttribute("role", "region");'
        f'el.setAttribute("aria-label", {label!r}); }});'
        for key, label in SCROLL_REGIONS.items()
    )
    # One observer per page: Streamlit redraws the boxes on every rerun.
    script = (
        f"(function () {{ function fix() {{ {fix} }} fix(); if (!window.ffScrollFix) {{"
        "window.ffScrollFix = new MutationObserver(fix);"
        "window.ffScrollFix.observe(document.body, {childList: true, subtree: true}); } })();"
    )
    st.html(f"<style>{css}</style><script>{script}</script>", unsafe_allow_javascript=True)


# ----------------------------------------------------------------------------- main


def main() -> None:
    init_state()
    st.html(f"<style>{theme.css()}</style>")
    ss = st.session_state
    render_sidebar()
    render_topbar()
    if ss.notice:
        st.error(ss.notice)
        ss.notice = None
    if ss.sample:
        st.html(
            theme.card_note(
                "Precomputed example",
                f"Computed on {ss.sample['generated']} with {', '.join(ss.sample['models'])}. "
                "Not a live run: no model is called now. You still make both decisions yourself.",
                "preference",
            )
        )
    if ss.view == "trace":
        render_trace()
        return
    render_sample_panel()
    steps = {
        1: step_call,
        2: step_facts,
        3: step_requirements,
        4: step_eligibility,
        5: step_drafts,
        6: step_export,
    }
    if ss.step in (1, 2):
        with st.container(key=f"card_step{ss.step}"):
            steps[ss.step]()
    else:
        steps[ss.step]()
    accessibility_fixes()


main()

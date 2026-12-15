"""The FastAPI application: a thin layer over the same functions the Streamlit app calls.

No logic of the agent lives here. Every route either reads a value that the graph already
holds, or hands a human answer to ``FundFitRun.resume`` (which validates it).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, FastAPI, Header, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from fundfit import dates
from fundfit.export import render_markdown
from fundfit.graph import (
    CHECKPOINT1_CHOICES,
    MAX_CALL_CHARS,
    FundFitRun,
    parse_checkpoint1,
)
from fundfit.ingest import IngestError, clean_text, fetch_url_text, text_from_pdf
from fundfit.providers.errors import AllProvidersFailed, ProviderError, quota_used_up
from fundfit.providers.registry import KEY_ENV, session_budget
from fundfit.readiness import answers_to_facts, missing_facts
from fundfit.sample_mode import (
    list_founders,
    list_precomputed,
    load_call,
    load_founder,
    load_precomputed,
)
from fundfit.schemas import Decision, Draft, FounderProfile, Requirement, Verdict
from fundfit.trace import Trace
from fundfit.ui_helpers import BANNER, STEPS, facts_from_text, facts_to_text, friendly_error
from fundfit.wiring import NoProviderError, deps_from_env, offline_deps

from . import present
from .schemas import (
    AnalyseIn,
    CallOut,
    CallTextIn,
    CallUrlIn,
    Checkpoint1In,
    Checkpoint2In,
    ConfigOut,
    FactOut,
    FactsOut,
    JobOut,
    MissingFactsIn,
    ProfileForm,
    SampleIn,
    SampleOut,
    SamplesOut,
    SessionOut,
    StateOut,
    TraceOut,
)
from .sessions import ApiError, Job, Session, SessionStore

LOG = logging.getLogger("fundfit.api")
MAX_PDF_BYTES = 5_000_000
MAX_BODY_BYTES = 2_500_000
MAX_URL_FETCHES = 10  # per session: the server reads a web page for the visitor
HEARTBEAT_S = 15.0

# Progress lines, as in the Streamlit app.
PROGRESS = {
    "ingest": "Call text read.",
    "extract": "Both readings are done.",
    "merge": "Every quote was checked against the text of the call.",
    "match": "Requirements compared with your facts.",
}
NO_KEY = (
    "No AI provider key is configured on this server. Add your own free key, "
    "or use the sample mode."
)
BUSY = "A step is still running. Wait for it to finish."

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)


# ------------------------------------------------------------------ middleware (plain ASGI)


class SecurityHeaders:
    """Same-origin only: no CORS, a strict content policy, nothing cached for the API."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def wrapped(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message["headers"] if k.lower() != b"cache-control"]
                keep = dict(message["headers"]).get(b"cache-control")
                if scope["path"].startswith("/api/"):
                    keep = b"no-store"
                headers += [
                    (b"content-security-policy", CSP.encode()),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                ]
                if keep:
                    headers.append((b"cache-control", keep))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, wrapped)


class BodyLimit:
    """Refuse a request body above the limit. The body is counted as it arrives (the length
    header is not trusted), then handed to the application as it was received."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        pdf = scope["path"].endswith("/call/pdf")
        limit = MAX_PDF_BYTES if pdf else MAX_BODY_BYTES
        message = "This PDF is larger than 5 MB." if pdf else "This request is too large."
        chunks: list[dict] = []
        total = 0
        while True:
            event = await receive()
            if event["type"] != "http.request":
                return  # the client left
            total += len(event.get("body", b""))
            if total > limit:
                response = JSONResponse({"message": message}, status_code=413)
                return await response(scope, receive, send)
            chunks.append(event)
            if not event.get("more_body"):
                break
        replay = iter(chunks)

        async def replayed():
            return next(replay, None) or await receive()

        await self.app(scope, replayed, send)


# --------------------------------------------------------------------------- application


@dataclass
class Context:
    env: dict[str, str]
    store: SessionStore
    limiters: dict
    deps_factory: Callable
    slots: threading.BoundedSemaphore


def create_app(
    *,
    env: Mapping[str, str] | None = None,
    deps_factory: Callable | None = None,
    web_dir: str | Path | None = None,
    store: SessionStore | None = None,
    max_analyses: int | None = None,
) -> FastAPI:
    env = dict(os.environ if env is None else env)
    ctx = Context(
        env=env,
        store=store if store is not None else SessionStore(),
        limiters={},  # one rate limiter per provider for every visitor: one free quota
        deps_factory=deps_factory or deps_from_env,
        slots=threading.BoundedSemaphore(max_analyses or int(env.get("FUNDFIT_MAX_ANALYSES", 2))),
    )
    app = FastAPI(title="FundFit", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.ctx = ctx
    api = APIRouter(prefix="/api")

    def need(sid: str) -> Session:
        return ctx.store.get(sid)

    def idle(s: Session) -> None:
        if s.busy:
            raise ApiError(409, BUSY)

    def waiting_for(s: Session, checkpoint: int) -> None:
        pending = s.snap.pending if s.snap else None
        if not pending or pending.get("checkpoint") != checkpoint:
            raise ApiError(409, f"The run is not waiting for checkpoint {checkpoint}.")

    def call_out(s: Session) -> CallOut:
        text = s.call_text
        return CallOut(
            name=s.call_name,
            url=s.call_url,
            characters=len(text),
            too_long=len(text) > MAX_CALL_CHARS,
            preview=text[:1500] + ("..." if len(text) > 1500 else ""),
            max_chars=MAX_CALL_CHARS,
        )

    def form_from(p: FounderProfile, facts_text: str | None = None) -> ProfileForm:
        return ProfileForm(
            country=p.country,
            legal_status=p.legal_status,
            company_age_months=p.company_age_months,
            sector=p.sector,
            stage=p.stage,
            team_size=p.team_size,
            facts_text=facts_to_text(p.facts) if facts_text is None else facts_text,
        )

    def available_samples() -> list[tuple[str, str]]:
        ok = []
        for call, founder in list_precomputed():
            try:
                load_call(call)
            except FileNotFoundError:  # a public call whose text was not downloaded
                continue
            ok.append((call, founder))
        return ok

    # ------------------------------------------------------------------ general

    @api.get("/health")
    def health() -> dict:
        return {"status": "ok", "hosted": env.get("FUNDFIT_HOSTED") == "1"}

    @api.get("/config", response_model=ConfigOut)
    def config() -> ConfigOut:
        return ConfigOut(
            banner=BANNER,
            steps=STEPS,
            max_call_chars=MAX_CALL_CHARS,
            max_pdf_bytes=MAX_PDF_BYTES,
            max_calls=session_budget(env).max_calls,
            hosted=env.get("FUNDFIT_HOSTED") == "1",
            live_available=any(env.get(k) for k in KEY_ENV.values()),
            providers=list(KEY_ENV),
        )

    @api.get("/samples", response_model=SamplesOut)
    def samples() -> SamplesOut:
        pairs = available_samples()
        return SamplesOut(
            samples=[
                SampleOut(
                    call=c,
                    founder=f,
                    label=f"{c.replace('_', ' ')} × {f.replace('_', ' ')}",
                    default=i == 0,
                )
                for i, (c, f) in enumerate(pairs)
            ],
            founders=list_founders(),
        )

    @api.get("/founders/{name}", response_model=ProfileForm)
    def founder(name: str) -> ProfileForm:
        if name not in list_founders():
            raise ApiError(404, "This example founder does not exist.")
        return form_from(load_founder(name))

    # ----------------------------------------------------------------- sessions

    @api.post("/sessions", response_model=SessionOut, status_code=201)
    def create_session() -> SessionOut:
        s = ctx.store.create()
        return SessionOut(
            id=s.id, expires_in_s=ctx.store.ttl_s, max_calls=session_budget(env).max_calls
        )

    @api.delete("/sessions/{sid}", status_code=204)
    def end_session(sid: str) -> Response:
        ctx.store.drop(sid)
        return Response(status_code=204)

    @api.post("/sessions/{sid}/reset", response_model=StateOut)
    def reset(sid: str) -> StateOut:
        s = need(sid)
        with s.lock:
            s.reset()
            return present.build_state(s)

    @api.get("/sessions/{sid}/state", response_model=StateOut)
    def state(sid: str) -> StateOut:
        return present.build_state(need(sid))

    @api.post("/sessions/{sid}/sample", response_model=StateOut)
    def load_sample(sid: str, body: SampleIn) -> StateOut:
        s = need(sid)
        idle(s)
        if (body.call, body.founder) not in available_samples():
            raise ApiError(404, "This example is not available.")
        payload = load_precomputed(body.call, body.founder)
        if payload is None:
            raise ApiError(404, "This example is not available.")
        with s.lock:
            s.reset()
            trace = Trace()
            run = FundFitRun(offline_deps(trace))
            snap = run.seed(payload["values"])
            s.run, s.snap, s.trace = run, snap, trace
            s.call_text = payload["values"]["call_text"]
            s.call_name = payload["values"].get("call_name", body.call)
            s.call_url = payload["values"].get("call_url", "")
            s.sample = {"generated": payload["generated"], "models": payload["models"]}
            return present.build_state(s)

    # --------------------------------------------------------------------- call

    @api.post("/sessions/{sid}/call/text", response_model=CallOut)
    def call_text(sid: str, body: CallTextIn) -> CallOut:
        s = need(sid)
        idle(s)
        s.call_text, s.call_url = clean_text(body.text), ""
        if body.name is not None:
            s.call_name = body.name.strip() or "My funding call"
        return call_out(s)

    @api.post("/sessions/{sid}/call/url", response_model=CallOut)
    def call_url(sid: str, body: CallUrlIn) -> CallOut:
        s = need(sid)
        idle(s)
        if s.fetches >= MAX_URL_FETCHES:
            raise ApiError(429, "Too many web addresses in this session. Paste the text instead.")
        s.fetches += 1
        try:
            s.call_text, s.call_url = fetch_url_text(body.url)
        except IngestError as exc:
            raise ApiError(422, str(exc)) from None
        if body.name is not None:
            s.call_name = body.name.strip() or "My funding call"
        return call_out(s)

    @api.post("/sessions/{sid}/call/pdf", response_model=CallOut)
    async def call_pdf(sid: str, request: Request, name: str | None = None) -> CallOut:
        s = need(sid)
        idle(s)
        data = await request.body()
        if len(data) > MAX_PDF_BYTES:
            raise ApiError(413, "This PDF is larger than 5 MB.")
        if not data.startswith(b"%PDF-"):
            raise ApiError(422, "This file could not be read as a PDF.")
        try:
            s.call_text = await run_in_threadpool(text_from_pdf, data)
        except IngestError as exc:
            raise ApiError(422, str(exc)) from None
        s.call_url = ""
        if name:
            s.call_name = name.strip()[:200] or "My funding call"
        return call_out(s)

    # ------------------------------------------------------------------- facts

    @api.put("/sessions/{sid}/profile", response_model=FactsOut)
    def put_profile(sid: str, body: ProfileForm) -> FactsOut:
        s = need(sid)
        idle(s)
        s.profile = FounderProfile(
            country=body.country or None,
            legal_status=body.legal_status or None,
            company_age_months=body.company_age_months,
            sector=body.sector or None,
            stage=body.stage or None,
            team_size=body.team_size,
            facts=facts_from_text(body.facts_text),
        )
        return FactsOut(facts=[FactOut(id=f.id, text=f.text) for f in s.profile.fact_table()])

    @api.post("/sessions/{sid}/missing-facts", response_model=ProfileForm)
    def missing(sid: str, body: MissingFactsIn) -> ProfileForm:
        """The answers join the facts, as in the Streamlit app. No model is called."""
        s = need(sid)
        idle(s)
        if not s.snap or not s.snap.values.get("requirements"):
            raise ApiError(409, "There is no analysis to add facts to.")
        v = s.snap.values
        reqs = [Requirement.model_validate(r) for r in v["requirements"]]
        verdicts = [Verdict.model_validate(x) for x in v.get("verdicts", [])]
        ids = [m.requirement_id for m in missing_facts(reqs, verdicts)]
        answers = [body.answers.get(i, "") for i in ids]
        if not any(a.strip() for a in answers):
            raise ApiError(422, "Write at least one answer first.")
        profile = FounderProfile.model_validate(v["profile"])
        text = answers_to_facts(facts_to_text(profile.facts), answers)
        with s.lock:
            s.run = s.snap = s.sample = s.profile = None
        return form_from(profile, text)

    @api.post("/sessions/{sid}/edit-facts", response_model=ProfileForm)
    def edit_facts(sid: str) -> ProfileForm:
        """ "Change my facts and analyse again": back to the form with the facts used."""
        s = need(sid)
        idle(s)
        if not s.snap or not s.snap.values.get("profile"):
            raise ApiError(409, "There is no analysis to go back from.")
        profile = FounderProfile.model_validate(s.snap.values["profile"])
        with s.lock:
            s.run = s.snap = s.sample = s.profile = None
        return form_from(profile)

    # ------------------------------------------------------------------ analyse

    def start_job(s: Session, kind: str, work: Callable[[Job], None]) -> JobOut:
        """Run ``work`` in a thread. One job per session, a few at a time on the server."""
        if not ctx.slots.acquire(blocking=False):
            raise ApiError(
                429,
                "Several analyses are already running on this free server. Wait a minute "
                "and try again, or use the sample mode.",
            )
        job = Job(id=uuid.uuid4().hex[:12], kind=kind, started=time.monotonic())
        s.job = job
        gen = s.generation

        def target() -> None:
            try:
                work(job)
                if job.state == "running":
                    job.finish()
            except NoProviderError:
                job.fail(NO_KEY)
            except (ProviderError, ValueError) as exc:
                job.fail(error_message(exc), offer_examples=offers_examples(exc))
            except Exception as exc:  # never show a stack trace to a visitor
                LOG.exception("job failed")
                job.fail(friendly_error(exc))
            finally:
                if s.generation == gen:
                    s.elapsed_s += (job.finished or time.monotonic()) - job.started
                ctx.slots.release()

        threading.Thread(target=target, daemon=True, name=f"job-{job.id}").start()
        return JobOut(job_id=job.id, kind=kind)  # type: ignore[arg-type]

    def error_message(exc: BaseException) -> str:
        if isinstance(exc, ValidationError):  # pydantic details are not for visitors
            return friendly_error(RuntimeError())
        return friendly_error(exc)

    def offers_examples(exc: BaseException) -> bool:
        return quota_used_up(exc) or isinstance(exc, AllProvidersFailed)

    @api.post("/sessions/{sid}/analyse", response_model=JobOut, status_code=202)
    def analyse(sid: str, body: AnalyseIn) -> JobOut:
        s = need(sid)
        idle(s)
        profile = s.profile
        if profile is None or not profile.fact_table():
            raise ApiError(
                422, "Give at least one fact or field, so there is something to compare."
            )
        if not s.call_text.strip():
            raise ApiError(422, "Add the text of the call first.")
        if len(s.call_text) > MAX_CALL_CHARS:
            raise ApiError(
                422,
                f"This call is too long ({len(s.call_text):,} characters). "
                f"The limit is {MAX_CALL_CHARS:,}.",
            )
        run_env = dict(env)
        own: frozenset[str] = frozenset()
        key = body.own_key.get_secret_value().strip() if body.own_key else ""
        if key:
            if body.own_provider not in KEY_ENV:
                raise ApiError(422, "Choose the provider of your key.")
            run_env[KEY_ENV[body.own_provider]] = key
            own = frozenset({body.own_provider})
        if not any(run_env.get(k) for k in KEY_ENV.values()):
            raise ApiError(422, NO_KEY)
        if s.budget is None:
            s.budget = session_budget(run_env)
        budget, call = s.budget, (s.call_text, s.call_name, s.call_url)
        gen = s.generation

        def work(job: Job) -> None:
            trace = Trace()  # kept in memory only: nothing is written to disk
            job.trace = trace
            job.emit("step", name="prepare", message="Preparing the models...")
            deps = ctx.deps_factory(
                run_env, trace, shared_limiters=ctx.limiters, own_key_providers=own, budget=budget
            )
            run = FundFitRun(deps)
            job.emit(
                "step",
                name="extract_start",
                message="Two models are reading the call. This is the longest step...",
            )
            snap = run.start(
                call_text=call[0],
                profile=profile,
                call_name=call[1],
                call_url=call[2],
                on_step=lambda n: (
                    job.emit("step", name=n, message=PROGRESS[n]) if n in PROGRESS else None
                ),
            )
            with s.lock:
                if s.generation == gen:
                    s.run, s.snap, s.trace, s.sample = run, snap, trace, None

        return start_job(s, "analyse", work)

    @api.get("/sessions/{sid}/events")
    async def events(
        sid: str, request: Request, last_event_id: str | None = Header(default=None)
    ) -> Response:
        s = need(sid)
        job = s.job
        if job is None:
            raise ApiError(404, "Nothing is running in this session.")
        try:
            last = int(last_event_id or 0)
        except ValueError:
            last = 0
        if job.state != "running" and not job.after(last):
            return Response(status_code=204)  # tells the browser not to reconnect

        async def stream():
            nonlocal last
            yield "retry: 3000\n\n"
            beat, seen = time.monotonic(), None
            while True:
                if await request.is_disconnected():
                    return
                fresh = job.after(last)
                for e in fresh:
                    last = e["id"]
                    yield f"id: {e['id']}\nevent: {e['type']}\ndata: {json.dumps(e['data'])}\n\n"
                    if e["type"] in ("done", "error"):
                        return
                trace = job.trace
                if trace is not None:
                    c = trace.summary()
                    sig = (c["calls"], c["total_tokens"], c["cache_hits"], c["errors"])
                    if sig != seen:
                        seen = sig
                        usage = {**c, "elapsed_s": round(time.monotonic() - job.started, 1)}
                        yield f"event: usage\ndata: {json.dumps(usage)}\n\n"
                if time.monotonic() - beat >= HEARTBEAT_S:
                    beat = time.monotonic()
                    yield ": keep-alive\n\n"
                await asyncio.sleep(0.25)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    # -------------------------------------------------------------- checkpoints

    @api.post("/sessions/{sid}/checkpoint1", response_model=JobOut, status_code=202)
    def checkpoint1(sid: str, body: Checkpoint1In) -> JobOut:
        s = need(sid)
        idle(s)
        waiting_for(s, 1)
        answer = {"choice": body.choice, "note": body.note}
        if body.choice not in CHECKPOINT1_CHOICES or len((body.note or "").strip()) < 3:
            raise ApiError(422, "Choose Apply or Do not apply, and write a short reason.")
        try:
            parse_checkpoint1(answer)
        except ValueError as exc:
            raise ApiError(422, str(exc)) from None
        run = s.run
        gen = s.generation

        def work(job: Job) -> None:
            job.trace = s.trace
            if body.choice == "apply" and not s.sample:
                job.emit("step", name="draft", message="Drafting the answers from your facts...")
            snap = run.resume(answer)
            with s.lock:
                if s.generation == gen:
                    s.snap = snap

        return start_job(s, "draft", work)

    @api.post("/sessions/{sid}/checkpoint2", response_model=StateOut)
    def checkpoint2(sid: str, body: Checkpoint2In) -> StateOut:
        s = need(sid)
        idle(s)
        waiting_for(s, 2)
        drafts = [Draft.model_validate(d) for d in s.snap.values.get("drafts", [])]
        answers = [item.model_dump() for item in body.answers]
        by_index = {a["index"]: a for a in answers}
        for i in range(len(drafts)):  # the same messages as the Streamlit app
            item = by_index.get(i)
            if item is None or item["action"] not in ("approve", "edit", "reject"):
                raise ApiError(
                    422, f"Choose Approve, Edit or Reject for answer {i + 1}. Nothing is automatic."
                )
            if item["action"] == "edit" and not [
                x for x in item["sentences"] or [] if x["text"].strip()
            ]:
                raise ApiError(422, f"Answer {i + 1} has no sentence left. Reject it instead.")
        for item in answers:
            if item["action"] == "edit":  # an emptied sentence is removed
                item["sentences"] = [x for x in item["sentences"] if x["text"].strip()]
        with s.lock:
            try:
                s.snap = s.run.resume(answers)
            except ValueError as exc:
                raise ApiError(422, error_message(exc)) from None
            return present.build_state(s)

    # ------------------------------------------------------------------- files

    def attachment(text: str, filename: str, media: str) -> Response:
        return Response(
            text,
            media_type=media,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @api.get("/sessions/{sid}/export.md")
    def export_md(sid: str) -> Response:
        s = need(sid)
        text = s.snap.values.get("export_markdown") if s.snap else None
        if not text:
            raise ApiError(404, "There is no export yet: finish both checkpoints first.")
        return attachment(text, "fundfit_answers.md", "text/markdown; charset=utf-8")

    @api.get("/sessions/{sid}/checklist.md")
    def checklist_md(sid: str) -> Response:
        """After "do not apply": requirements, checklist and decisions, no answer."""
        s = need(sid)
        v = s.snap.values if s.snap else {}
        if v.get("status") != "stopped":
            raise ApiError(404, "There is no checklist to download.")
        text = render_markdown(
            call_name=v.get("call_name", ""),
            call_url=v.get("call_url", ""),
            requirements=[Requirement.model_validate(r) for r in v.get("requirements", [])],
            verdicts=[Verdict.model_validate(x) for x in v.get("verdicts", [])],
            drafts=[],
            decisions=[Decision.model_validate(d) for d in v.get("decisions", [])],
        )
        return attachment(text, "fundfit_checklist.md", "text/markdown; charset=utf-8")

    @api.get("/sessions/{sid}/dates.ics")
    def dates_ics(sid: str) -> Response:
        s = need(sid)
        v = s.snap.values if s.snap else {}
        now = dates.today()
        reqs = [Requirement.model_validate(r) for r in v.get("requirements", [])]
        upcoming = [k for k in dates.key_dates(reqs, now) if (k.end or k.start) >= now]
        if not upcoming:
            raise ApiError(404, "There is no coming date to add to a calendar.")
        text = dates.to_ics(upcoming, v.get("call_name", "Funding call"))
        return attachment(text, "fundfit_dates.ics", "text/calendar; charset=utf-8")

    @api.get("/sessions/{sid}/trace", response_model=TraceOut)
    def trace(sid: str) -> TraceOut:
        s = need(sid)
        return TraceOut(cost=present.cost(s), rows=present.trace_rows(s))

    app.include_router(api)

    # ------------------------------------------------------------------- errors

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse({"message": exc.message}, status_code=exc.status)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = "This page does not exist." if exc.status_code == 404 else "Request refused."
        return JSONResponse({"message": message}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ())[1:]) or "request"
        return JSONResponse(
            {"message": f"Check {where}: {first.get('msg', 'not valid')}."}, status_code=422
        )

    @app.exception_handler(Exception)
    async def crash(request: Request, exc: Exception) -> JSONResponse:
        LOG.error("unhandled error on %s", request.url.path, exc_info=exc)
        return JSONResponse({"message": friendly_error(exc)}, status_code=500)

    # ------------------------------------------------------------------- static

    if web_dir is not None:
        root = Path(web_dir).resolve()

        @app.get("/{path:path}", include_in_schema=False)
        def page(path: str) -> Response:
            if path.startswith("api/") or not (root / "index.html").exists():
                raise ApiError(404, "This page does not exist.")
            target = (root / path).resolve()
            if path and target.is_file() and root in target.parents:
                cache = (
                    "public, max-age=31536000, immutable"
                    if path.startswith("assets/")
                    else "no-cache"
                )
                return FileResponse(target, headers={"Cache-Control": cache})
            return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})

    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(BodyLimit)
    app.add_middleware(SecurityHeaders)
    return app

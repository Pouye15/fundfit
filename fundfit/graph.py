"""LangGraph pipeline with two human checkpoints.

    ingest -> extract -> merge -> match -> [checkpoint 1] -> draft -> check
           -> [checkpoint 2] -> export

Checkpoint 1: the human sees knockout requirements, verdicts and unknowns and chooses
``apply`` or ``do_not_apply`` with a short reason. The agent never decides this.
Checkpoint 2: for every draft the human chooses ``approve``, ``edit`` or ``reject``.
Only approved or edited drafts are exported. Nothing is approved automatically: a missing
answer is an error.

The state holds plain JSON data only (no model objects), so any checkpointer can store it.
Model calls use the provider objects given in ``Deps``: the same rate limiter and cache
serve extraction, matching and drafting.
"""

from __future__ import annotations

import operator
import uuid
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .checks import check_draft
from .draft import DEFAULT_QUESTIONS, draft_answers
from .export import render_markdown
from .extract import Chat, ExtractionResult, merge_candidates, run_models
from .match import match_requirements
from .schemas import (
    INFORMATIVE_KINDS,
    Decision,
    Draft,
    DraftSentence,
    FounderProfile,
    Requirement,
    Verdict,
)
from .trace import Trace

MAX_CALL_CHARS = 60_000
CHECKPOINT1_CHOICES = ("apply", "do_not_apply")
CHECKPOINT2_ACTIONS = ("approve", "edit", "reject")


class State(TypedDict, total=False):
    call_text: str
    call_name: str
    call_url: str
    profile: dict
    questions: list[str]
    run: dict  # output of the model step, before the merge
    requirements: list[dict]
    rejected: list[dict]
    extraction: dict  # stats, warnings and usage of the extraction
    verdicts: list[dict]
    match_warnings: list[str]
    drafts: list[dict]
    draft_warnings: list[str]
    precomputed: bool  # sample mode: drafts were computed ahead of time
    decisions: Annotated[list[dict], operator.add]
    status: str  # running | stopped | done
    export_markdown: str


@dataclass
class Deps:
    """The models and tools the graph uses. Never stored in the state."""

    extractors: Sequence[Chat]
    matcher: Chat
    drafter: Chat
    trace: Trace | None = None


# --------------------------------------------------------------- human answers


def parse_checkpoint1(answer: Any, subject: str = "") -> Decision:
    """Validate the human answer at checkpoint 1. Raises ValueError if it is not valid."""
    if not isinstance(answer, dict):
        raise ValueError("checkpoint 1 needs an answer: {'choice': ..., 'note': ...}")
    choice = answer.get("choice")
    if choice not in CHECKPOINT1_CHOICES:
        raise ValueError(f"choice must be one of {CHECKPOINT1_CHOICES}, got {choice!r}")
    note = str(answer.get("note") or "").strip()
    if len(note) < 3:
        raise ValueError("a short reason is required")
    return Decision(checkpoint=1, choice=choice, note=note, subject=subject)


def parse_checkpoint2(
    answers: Any, drafts: list[Draft], profile: FounderProfile
) -> tuple[list[Draft], list[Decision]]:
    """Apply the human answers to the drafts. Every draft needs exactly one answer."""
    if not isinstance(answers, list):
        raise ValueError("checkpoint 2 needs a list with one answer per draft")
    by_index: dict[int, dict] = {}
    for item in answers:
        if not isinstance(item, dict) or not isinstance(item.get("index"), int):
            raise ValueError("every answer needs an integer 'index'")
        if item["index"] in by_index:
            raise ValueError(f"two answers for draft {item['index']}")
        by_index[item["index"]] = item
    if set(by_index) != set(range(len(drafts))):
        raise ValueError("every draft needs an answer: nothing is approved automatically")

    facts = profile.fact_table()
    result: list[Draft] = []
    decisions: list[Decision] = []
    for i, draft in enumerate(drafts):
        item = by_index[i]
        action = item.get("action")
        if action not in CHECKPOINT2_ACTIONS:
            raise ValueError(f"action must be one of {CHECKPOINT2_ACTIONS}, got {action!r}")
        status = {"approve": "approved", "reject": "rejected", "edit": "edited"}[action]
        if action == "edit":
            draft, changed = _apply_edit(draft, item.get("sentences"), facts)
            status = "edited" if changed else "approved"
        result.append(draft.model_copy(update={"status": status}))
        choice = {"approved": "approve", "edited": "edit", "rejected": "reject"}[status]
        decisions.append(
            Decision(
                checkpoint=2,
                choice=choice,
                note=str(item.get("note") or "").strip(),
                subject=draft.question,
            )
        )
    return result, decisions


def _apply_edit(draft: Draft, sentences: Any, facts) -> tuple[Draft, bool]:
    if not isinstance(sentences, list) or not sentences:
        raise ValueError("an edit needs the new list of sentences")
    new: list[DraftSentence] = []
    changed = len(sentences) != len(draft.sentences)
    for j, raw in enumerate(sentences):
        text = str(raw.get("text", "")).strip()
        if not text:
            raise ValueError("an edited sentence cannot be empty")
        ids = list(dict.fromkeys(raw.get("fact_ids") or []))
        before = draft.sentences[j] if j < len(draft.sentences) else None
        differs = before is None or before.text.strip() != text or before.fact_ids != ids
        changed = changed or differs
        was_edited = before is not None and before.edited
        new.append(DraftSentence(text=text, fact_ids=ids, edited=differs or was_edited))
    edited = draft.model_copy(update={"sentences": new})
    return check_draft(edited, facts), changed


# ------------------------------------------------------------------- the graph


def review_items(requirements: list[dict], verdicts: list[dict]) -> list[dict]:
    reqs = {r["id"]: r for r in requirements}
    return [{"requirement": reqs[v["requirement_id"]], "verdict": v} for v in verdicts]


def build_graph(deps: Deps, checkpointer: Any = None):
    trace = deps.trace

    def step(name: str):
        return trace.step(name) if trace else nullcontext()

    def ingest(state: State) -> dict:
        with step("ingest"):
            text = state.get("call_text", "")
            if not text.strip():
                raise ValueError("the call text is empty")
            if len(text) > MAX_CALL_CHARS:
                raise ValueError(
                    f"the call is too long ({len(text)} > {MAX_CALL_CHARS} characters)"
                )
            profile = FounderProfile.model_validate(state.get("profile") or {})
            return {
                "profile": profile.model_dump(),
                "questions": list(state.get("questions") or DEFAULT_QUESTIONS),
                "status": "running",
            }

    def extract(state: State) -> dict:
        run = run_models(state["call_text"], deps.extractors)  # model calls are traced
        return {"run": run.model_dump()}

    def merge(state: State) -> dict:
        with step("merge"):
            from .extract import ExtractionRun

            run = ExtractionRun.model_validate(state["run"])
            result: ExtractionResult = merge_candidates(state["call_text"], run)
            return {
                "requirements": [r.model_dump() for r in result.requirements],
                "rejected": [r.model_dump() for r in result.rejected],
                "extraction": result.model_dump(exclude={"requirements", "rejected"}),
            }

    def match(state: State) -> dict:
        reqs = [Requirement.model_validate(r) for r in state["requirements"]]
        profile = FounderProfile.model_validate(state["profile"])
        result = match_requirements(reqs, profile, deps.matcher)
        return {
            "verdicts": [v.model_dump() for v in result.verdicts],
            "match_warnings": result.warnings,
        }

    def checkpoint1(state: State) -> dict:
        items = review_items(state["requirements"], state["verdicts"])
        payload = {
            "checkpoint": 1,
            "items": items,  # knockouts first; informative requirements have no verdict
            "informative": [r for r in state["requirements"] if r["kind"] in INFORMATIVE_KINDS],
            "knockouts": [i for i in items if i["requirement"]["kind"] == "knockout"],
            "unknowns": [i for i in items if i["verdict"]["status"] == "unknown"],
            "to_confirm": [i for i in items if i["requirement"]["confidence"] == "medium"],
            "rejected": state.get("rejected", []),
        }
        answer = interrupt(payload)
        decision = parse_checkpoint1(answer, state.get("call_name", ""))
        if trace:
            trace.record("decision", checkpoint=1, choice=decision.choice)
        return {
            "decisions": [decision.model_dump(mode="json")],
            "status": "running" if decision.choice == "apply" else "stopped",
        }

    def after_checkpoint1(state: State) -> str:
        return "draft" if state.get("status") == "running" else END

    def draft(state: State) -> dict:
        if state.get("precomputed") and state.get("drafts"):
            return {}  # sample mode: the drafts were computed ahead of time
        profile = FounderProfile.model_validate(state["profile"])
        result = draft_answers(state["questions"], profile, deps.drafter)
        return {
            "drafts": [d.model_dump() for d in result.drafts],
            "draft_warnings": result.warnings,
        }

    def check(state: State) -> dict:
        if state.get("precomputed"):
            return {}  # already checked when it was computed
        with step("check"):
            facts = FounderProfile.model_validate(state["profile"]).fact_table()
            checked = [check_draft(Draft.model_validate(d), facts) for d in state["drafts"]]
            return {"drafts": [d.model_dump() for d in checked]}

    def checkpoint2(state: State) -> dict:
        answers = interrupt({"checkpoint": 2, "drafts": state["drafts"]})
        profile = FounderProfile.model_validate(state["profile"])
        drafts = [Draft.model_validate(d) for d in state["drafts"]]
        drafts, decisions = parse_checkpoint2(answers, drafts, profile)
        if trace:
            for d in decisions:
                trace.record("decision", checkpoint=2, choice=d.choice)
        return {
            "drafts": [d.model_dump() for d in drafts],
            "decisions": [d.model_dump(mode="json") for d in decisions],
        }

    def export(state: State) -> dict:
        with step("export"):
            text = render_markdown(
                call_name=state.get("call_name", ""),
                call_url=state.get("call_url", ""),
                requirements=[Requirement.model_validate(r) for r in state["requirements"]],
                verdicts=[Verdict.model_validate(v) for v in state["verdicts"]],
                drafts=[Draft.model_validate(d) for d in state["drafts"]],
                decisions=[Decision.model_validate(d) for d in state.get("decisions", [])],
                usage=trace.summary() if trace else None,
            )
            return {"export_markdown": text, "status": "done"}

    g = StateGraph(State)
    for name, fn in [
        ("ingest", ingest),
        ("extract", extract),
        ("merge", merge),
        ("match", match),
        ("checkpoint1", checkpoint1),
        ("draft", draft),
        ("check", check),
        ("checkpoint2", checkpoint2),
        ("export", export),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "ingest")
    g.add_edge("ingest", "extract")
    g.add_edge("extract", "merge")
    g.add_edge("merge", "match")
    g.add_edge("match", "checkpoint1")
    g.add_conditional_edges("checkpoint1", after_checkpoint1, {"draft": "draft", END: END})
    g.add_edge("draft", "check")
    g.add_edge("check", "checkpoint2")
    g.add_edge("checkpoint2", "export")
    g.add_edge("export", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())


# ------------------------------------------------------------------- the runner


@dataclass
class Snapshot:
    values: dict
    pending: dict | None  # payload of the checkpoint waiting for the human, if any

    @property
    def done(self) -> bool:
        return self.values.get("status") in ("done", "stopped")


class FundFitRun:
    """One run of the graph (one thread). The UI calls ``start``, then ``resume``."""

    def __init__(self, deps: Deps, *, checkpointer: Any = None, thread_id: str | None = None):
        self.graph = build_graph(deps, checkpointer)
        self.config = {"configurable": {"thread_id": thread_id or uuid.uuid4().hex}}

    def start(
        self,
        *,
        call_text: str,
        profile: FounderProfile,
        call_name: str = "",
        call_url: str = "",
        questions: Sequence[str] | None = None,
        on_step: Callable[[str], None] | None = None,
    ) -> Snapshot:
        """Run until the first checkpoint. ``on_step`` is told the name of each finished step,
        so the interface can show progress during a long free-tier run."""
        state: State = {
            "call_text": call_text,
            "call_name": call_name,
            "call_url": call_url,
            "profile": profile.model_dump(),
            "decisions": [],
        }
        if questions:
            state["questions"] = list(questions)
        self._drive(state, on_step)
        return self.snapshot()

    def _drive(self, value: Any, on_step: Callable[[str], None] | None) -> None:
        if on_step is None:
            self.graph.invoke(value, self.config)
            return
        for update in self.graph.stream(value, self.config, stream_mode="updates"):
            for node in update:
                if not node.startswith("__"):
                    on_step(node)

    def resume(self, answer: Any) -> Snapshot:
        if answer is None:  # LangGraph cannot resume with None; and None is no decision
            raise ValueError("an answer from the human is required")
        self._validate(answer)  # a bad answer must never reach the graph: it would be replayed
        self.graph.invoke(Command(resume=answer), self.config)
        return self.snapshot()

    def _validate(self, answer: Any) -> None:
        current = self.snapshot()
        if current.pending is None:
            raise ValueError("the run is not waiting for a human answer")
        if current.pending["checkpoint"] == 1:
            parse_checkpoint1(answer)
        else:
            drafts = [Draft.model_validate(d) for d in current.values["drafts"]]
            profile = FounderProfile.model_validate(current.values["profile"])
            parse_checkpoint2(answer, drafts, profile)

    def seed(self, values: dict) -> Snapshot:
        """Sample mode: start as if matching had just finished, then stop at checkpoint 1.

        Stored drafts are checked again with the current deterministic checker (no model call),
        so a stored example never shows less than today's checks would flag."""
        values = dict(values)
        if values.get("drafts") and values.get("profile"):
            facts = FounderProfile.model_validate(values["profile"]).fact_table()
            values["drafts"] = [
                check_draft(Draft.model_validate(d), facts).model_dump() for d in values["drafts"]
            ]
        self.graph.update_state(
            self.config, {**values, "precomputed": True, "decisions": []}, as_node="match"
        )
        self.graph.invoke(None, self.config)
        return self.snapshot()

    def snapshot(self) -> Snapshot:
        state = self.graph.get_state(self.config)
        pending = None
        for task in state.tasks:
            if task.interrupts:
                pending = task.interrupts[0].value
                break
        return Snapshot(values=dict(state.values), pending=pending)


__all__ = [
    "Deps",
    "FundFitRun",
    "Snapshot",
    "build_graph",
    "parse_checkpoint1",
    "parse_checkpoint2",
]

"""The evaluation runner with a fake model: what is kept, redone or refused. No network."""

import json

from eval import run_eval
from fundfit.graph import Deps
from fundfit.providers.base import Usage
from fundfit.schemas import DraftOutput, ExtractionOutput, MatchOutput

CALL = "Applicants must be registered in Senegal."


class FakeChat:
    def __init__(self, label):
        self.label = label

    def chat(self, messages, schema, temperature=0, **kwargs):
        if schema is ExtractionOutput:
            reply = {"requirements": [{"kind": "knockout", "text": "Registered.", "quote": CALL}]}
        elif schema is MatchOutput:
            verdict = {"requirement_id": "R1", "status": "met", "reason": "F1", "fact_ids": ["F1"]}
            reply = {"verdicts": [verdict]}
        else:
            assert schema is DraftOutput
            reply = {"sentences": [{"text": "We are here.", "fact_ids": ["F1"]}]}
        return schema.model_validate(reply), Usage(provider=self.label, model="m", calls=1)


def test_runner_stores_a_case_and_redoes_an_old_matcher(monkeypatch, tmp_path):
    first, second = FakeChat("a"), FakeChat("b")
    saved = []
    monkeypatch.setattr(run_eval, "ROOT", tmp_path)
    monkeypatch.setattr(run_eval, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(run_eval, "REVIEW", tmp_path / "review.csv")
    monkeypatch.setattr(run_eval, "list_calls", lambda: ["c"])
    monkeypatch.setattr(run_eval, "list_founders", lambda: ["dakar_amina"])
    monkeypatch.setattr(run_eval, "load_call", lambda name: (CALL, "https://example.org"))
    monkeypatch.setattr(run_eval, "save_precomputed", lambda *a, **k: saved.append(a))
    monkeypatch.setattr(
        run_eval,
        "deps_from_env",
        lambda env, trace: Deps(extractors=[first, second], matcher=first, drafter=first),
    )
    assert run_eval.main([]) == 0
    path = tmp_path / "results" / "c__dakar_amina.json"
    case = json.loads(path.read_text())
    assert case["matcher"] == run_eval.MATCHER_VERSION
    assert (tmp_path / "review.csv").exists()

    case["matcher"] = 1  # a result of the old matcher is matched again, drafts are kept
    case["drafts"][0]["sentences"][0]["text"] = "Kept as it was."
    path.write_text(json.dumps(case))
    assert run_eval.main([]) == 0
    again = json.loads(path.read_text())
    assert again["matcher"] == run_eval.MATCHER_VERSION
    assert again["drafts"][0]["sentences"][0]["text"] == "Kept as it was."
    assert len(saved) == 2

"""Lesson 6's slow reranking must survive a stop: finished questions are saved, a rerun only does the rest."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from lessons.l06_rerank import experiment
from lessons.l06_rerank.checkpoint import RankingStore, question_key

CHUNKS = [SimpleNamespace(text=f"chunk {i}") for i in range(6)]
QUESTIONS = [SimpleNamespace(q=f"question {i}") for i in range(5)]
FIRST = [[0, 1, 2], [1, 2, 3], [2, 3, 4], [3, 4, 5], [4, 5, 0]]
SETUP = experiment.Setup("Org/some-reranker", "cpu")


class FakeModel:
    """Ranks the candidates in reverse; can be told to die after some questions (a stopped run)."""

    def __init__(self, die_after: int | None = None):
        self.calls = 0
        self.die_after = die_after

    def rerank(self, question: str, texts: list[str]) -> tuple[list[int], float]:
        if self.die_after is not None and self.calls == self.die_after:
            raise KeyboardInterrupt
        self.calls += 1
        return list(reversed(range(len(texts)))), 0.5


@pytest.fixture(autouse=True)
def checkpoint_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(experiment, "CHECKPOINTS", tmp_path)
    return tmp_path


def run(model: FakeModel):
    return experiment.reranked(SETUP, "embeddings", model, CHUNKS, QUESTIONS, FIRST)


def test_a_stopped_run_resumes_instead_of_starting_over():
    with pytest.raises(KeyboardInterrupt):
        run(FakeModel(die_after=3))
    resumed = FakeModel()
    rankings, seconds = run(resumed)
    assert resumed.calls == 2  # only the two questions that were not finished
    assert rankings == [list(reversed(c)) for c in FIRST]
    assert seconds == [0.5] * 5


def test_a_finished_setup_does_not_call_the_model_at_all():
    run(FakeModel())
    again = FakeModel()
    run(again)
    assert again.calls == 0


def test_numpy_candidates_from_the_first_stage_can_be_saved():
    numpy_first = [list(np.array(candidates, dtype=np.int64)) for candidates in FIRST]
    rankings, _ = experiment.reranked(SETUP, "embeddings", FakeModel(), CHUNKS, QUESTIONS, numpy_first)
    assert rankings == [list(reversed(c)) for c in FIRST]
    again = FakeModel()
    experiment.reranked(SETUP, "embeddings", again, CHUNKS, QUESTIONS, FIRST)  # same ids as plain ints
    assert again.calls == 0


def test_a_changed_first_stage_does_not_reuse_old_rankings():
    run(FakeModel())
    changed = [list(reversed(c)) for c in FIRST]
    fresh = FakeModel()
    experiment.reranked(SETUP, "embeddings", fresh, CHUNKS, QUESTIONS, changed)
    assert fresh.calls == 5


def test_a_line_cut_off_by_a_power_loss_is_ignored_and_does_not_corrupt_the_next_line(tmp_path, capsys):
    path = tmp_path / "scores.jsonl"
    store = RankingStore(path)
    key = question_key("question 0", [0, 1])
    store.add(0, key, [1, 0], 0.4)
    with path.open("a", encoding="utf-8") as handle:
        handle.write('{"i": 1, "key": "abc", "ranking": [2')  # no newline: the write was cut off
    reopened = RankingStore(path)
    assert reopened.get(0, key).ranking == [1, 0]
    assert "ignored 1 damaged line" in capsys.readouterr().out
    reopened.add(2, "def", [3], 0.1)
    assert RankingStore(path).get(2, "def").ranking == [3]

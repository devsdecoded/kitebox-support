"""Lesson 1: the window for a "nothing is cut" run is sized from the prompt's real token count."""

from types import SimpleNamespace

from lessons.l01_paste_everything import experiment


def questions():
    return [SimpleNamespace(q="short"), SimpleNamespace(q="a much longer customer question about opened earbuds")]


def test_window_holds_a_prompt_far_bigger_than_the_old_65k_counting_window(monkeypatch):
    monkeypatch.setattr(experiment, "tokens_in", lambda system, question: 174_625)
    window = experiment.window_for("help center", questions())
    assert window % 1024 == 0
    assert window >= 174_625 + experiment.CHAT_TEMPLATE_TOKENS + 400 + 256
    assert window - 1024 < 174_625 + experiment.CHAT_TEMPLATE_TOKENS + 400 + 256  # the smallest such multiple


def test_window_uses_the_longest_question(monkeypatch):
    seen = []
    monkeypatch.setattr(experiment, "tokens_in", lambda system, question: seen.append(question) or 1000)
    experiment.window_for("help center", questions())
    assert seen == ["a much longer customer question about opened earbuds"]

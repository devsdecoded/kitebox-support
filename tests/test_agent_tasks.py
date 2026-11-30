"""The agent task set must agree with the policy engine and the store."""

from __future__ import annotations

from evals.agent_dataset import Category, count_by_category, load_agent_tasks
from kitebox.store import StoreRepository
from kitebox.store.seeding import build_database
from scripts.validate_agent_tasks import validate


def test_tasks_validate_against_a_fresh_database(tmp_path):
    path = tmp_path / "kitebox.db"
    build_database(path)
    problems = validate(StoreRepository.open(path), load_agent_tasks())
    assert problems == []


def test_forty_tasks_cover_every_category():
    tasks = load_agent_tasks()
    counts = count_by_category(tasks)
    assert len(tasks) == 40 and set(counts) == {c.value for c in Category}
    assert all(n >= 2 for n in counts.values())

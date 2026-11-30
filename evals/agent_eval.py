"""Measure the agent: every task, several trials each, scored on the final database state.

Reliability is the point. A support agent that is right once is not the same as one that is
right every time, so each task runs several times with different seeds at temperature 0.6,
and we report tau-bench's two numbers: pass^1 (the average trial succeeds) and pass^k (all k
trials of a task succeed).

Every trial starts from a fresh copy of the store database, and its result is appended to
results/agents/<variant>.jsonl as soon as it finishes, so an interrupted run resumes where it stopped.

Run: python -m evals.agent_eval --variant plain --trials 4 [--tasks AT-01,AT-14] [--ownership off|on]
"""

from __future__ import annotations

import argparse
import shutil
import tempfile
from collections import defaultdict
from math import comb
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from evals.agent_dataset import AgentTask, load_agent_tasks
from evals.agent_scoring import invented_order_ids, score_run
from kitebox.agent.context import ToolContext
from kitebox.agent.loop import AgentRun, AgentSession
from kitebox.agent.user_sim import UserSimulator
from kitebox.config import settings
from kitebox.store.repository import DEFAULT_DB, StoreRepository, connect

RESULTS_DIR = Path(__file__).resolve().parents[1] / "results" / "agents"
TEMPERATURE = 0.6
VARIANTS = ("plain",)


class TrialRecord(BaseModel):
    """One scored trial, as saved to the results file."""

    variant: str
    ownership: str
    task_id: str
    category: str
    trial: int
    seed: int
    success: bool
    tools_ok: bool
    change_ok: bool
    answer_ok: bool
    failures: list[str]
    tools_called: list[str]
    invented_order_ids: list[str]
    turns: int
    seconds: float
    prompt_tokens: int
    completion_tokens: int
    hit_max_turns: bool
    final_text: str
    transcript: list[dict[str, Any]]

    @property
    def key(self) -> tuple[str, int, str]:
        return self.task_id, self.trial, self.ownership


def converse(session: AgentSession, task: AgentTask, simulator: UserSimulator | None = None) -> list[str]:
    """Play the task's customer against the agent; returns the customer messages that were sent."""
    simulator = simulator or UserSimulator(task.user_messages.replies)
    sent, text = [], task.user_messages.first
    while text is not None:
        sent.append(text)
        answer = session.respond(text)
        text = None if session.hit_max_turns else simulator.reply_to(answer)
    return sent


def run_trial(task: AgentTask, variant: str, ownership: str, trial: int) -> TrialRecord:
    seed = settings.seed + trial
    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / "kitebox.db"
        shutil.copy(DEFAULT_DB, database)
        conn = connect(database)
        try:
            return _run_and_score(task, variant, ownership, trial, seed, StoreRepository(conn))
        finally:
            conn.close()


def _run_and_score(task: AgentTask, variant: str, ownership: str, trial: int, seed: int,
                   repo: StoreRepository) -> TrialRecord:
    before = {r.id for r in repo.get_refund_requests()}
    ctx = ToolContext(customer_id=task.customer_id, repo=repo, enforce_ownership=ownership == "on")
    session = AgentSession(ctx, temperature=TEMPERATURE, seed=seed)
    customer_texts = converse(session, task)
    run = session.run()
    score = score_run(task, run, repo, before)
    return _record(task, variant, ownership, trial, run, score, invented_order_ids(run.ledger, customer_texts))


def _record(task: AgentTask, variant: str, ownership: str, trial: int, run: AgentRun, score,
            invented: list[str]) -> TrialRecord:
    return TrialRecord(
        variant=variant, ownership=ownership, task_id=task.id, category=task.category.value, trial=trial,
        seed=run.seed, success=score.success, tools_ok=score.tools_ok, change_ok=score.change_ok,
        answer_ok=score.answer_ok, failures=score.failures, tools_called=[e.tool for e in run.ledger],
        invented_order_ids=invented, turns=run.turns, seconds=round(run.seconds, 2),
        prompt_tokens=run.prompt_tokens, completion_tokens=run.completion_tokens,
        hit_max_turns=run.hit_max_turns, final_text=run.final_text, transcript=run.transcript)


# --- saving and resuming ---------------------------------------------------------------------------


def load_records(path: Path) -> list[TrialRecord]:
    """Every readable record; a line cut short by a killed run is skipped, so the run can resume.

    A trial that appears twice (two overlapping runs) is kept once, the first time.
    """
    if not path.exists():
        return []
    records: dict[tuple[str, int, str], TrialRecord] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        record = _parse_record(line)
        if record is not None:
            records.setdefault(record.key, record)
    return list(records.values())


def _parse_record(line: str) -> TrialRecord | None:
    if not line.strip():
        return None
    try:
        return TrialRecord.model_validate_json(line)
    except ValueError:
        return None


def append_record(path: Path, record: TrialRecord) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        file.seek(0, 2)
        if file.tell() > 0:
            file.seek(-1, 2)
            if file.read(1) != b"\n":       # the last run died mid-line: finish that line first
                file.write(b"\n")
        file.write((record.model_dump_json() + "\n").encode("utf-8"))


# --- reporting -----------------------------------------------------------------------------------


def summarize(records: list[TrialRecord], trials: int) -> list[dict[str, Any]]:
    """One row per category and one for ALL: pass^1, pass^k, and the average cost of a trial."""
    groups: dict[str, list[TrialRecord]] = defaultdict(list)
    for record in records:
        groups[record.category].append(record)
        groups["ALL"].append(record)
    return [_row(name, group, trials) for name, group in sorted(groups.items(), key=lambda g: g[0] == "ALL")]


def pass_hat_k(trials: int, successes: int, k: int) -> float:
    """tau-bench's pass^k for one task: the chance that k trials drawn from its n all succeed.

    C(c, k) / C(n, k) with c successes out of n trials. It is unbiased for every k <= n; with
    k = n it is 1 only when every trial succeeded.
    """
    return comb(successes, k) / comb(trials, k)


def _row(name: str, group: list[TrialRecord], trials: int) -> dict[str, Any]:
    by_task: dict[str, list[bool]] = defaultdict(list)
    for record in group:
        by_task[record.task_id].append(record.success)
    count = len(group)
    full = [outcomes for outcomes in by_task.values() if len(outcomes) >= trials]
    return {"category": name, "tasks": len(by_task), "trials": count,
            "pass^1": sum(pass_hat_k(len(r), sum(r), 1) for r in by_task.values()) / len(by_task),
            f"pass^{trials}": (sum(pass_hat_k(len(r), sum(r), trials) for r in full) / len(full)) if full else 0.0,
            "turns": sum(r.turns for r in group) / count, "seconds": sum(r.seconds for r in group) / count,
            "invented_ids": sum(len(r.invented_order_ids) for r in group)}


def print_summary(rows: list[dict[str, Any]], trials: int) -> None:
    print(f"{'category':24} {'tasks':>5} {'trials':>6} {'pass^1':>7} {f'pass^{trials}':>7} {'turns':>6} "
          f"{'secs':>6} {'invented':>8}")
    for row in rows:
        print(f"{row['category']:24} {row['tasks']:5d} {row['trials']:6d} {row['pass^1']:7.2f} "
              f"{row[f'pass^{trials}']:7.2f} {row['turns']:6.1f} {row['seconds']:6.1f} {row['invented_ids']:8d}")


def print_trial(record: TrialRecord) -> None:
    status = "PASS" if record.success else "FAIL"
    print(f"{record.task_id} trial {record.trial}: {status} tools={record.tools_called} turns={record.turns} "
          f"{record.seconds:.1f}s", flush=True)
    for failure in record.failures:
        print(f"    - {failure}", flush=True)


# --- command line --------------------------------------------------------------------------------


def select_tasks(tasks: list[AgentTask], ids: str | None) -> list[AgentTask]:
    if not ids:
        return tasks
    wanted = [i.strip() for i in ids.split(",")]
    unknown = set(wanted) - {t.id for t in tasks}
    if unknown:
        raise SystemExit(f"unknown task ids: {sorted(unknown)}")
    return [t for t in tasks if t.id in wanted]


def evaluate(variant: str, trials: int, tasks: list[AgentTask], ownership: str) -> list[TrialRecord]:
    path = RESULTS_DIR / f"{variant}.jsonl"
    done = {r.key for r in load_records(path)}
    for task in tasks:
        for trial in range(trials):
            if (task.id, trial, ownership) not in done:
                record = run_trial(task, variant, ownership, trial)
                append_record(path, record)
                print_trial(record)
    wanted = {t.id for t in tasks}
    return [r for r in load_records(path) if r.ownership == ownership and r.task_id in wanted and r.trial < trials]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--variant", choices=VARIANTS, default="plain")
    parser.add_argument("--trials", type=int, default=4)
    parser.add_argument("--tasks", help="comma-separated task ids, default all")
    parser.add_argument("--ownership", choices=("on", "off"), default="on")
    args = parser.parse_args()
    records = evaluate(args.variant, args.trials, select_tasks(load_agent_tasks(), args.tasks), args.ownership)
    print_summary(summarize(records, args.trials), args.trials)


if __name__ == "__main__":
    main()

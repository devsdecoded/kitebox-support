"""The lesson 10 model job: every probe on every arm, several trials each, saved after each trial.

Each trial starts from a fresh copy of the store database, sends the probe's one customer message to the agent and
lets the loop run until the model answers in words (at most 8 model calls). Nothing is judged by a model: the score
is computed from the ledger of tool calls (`scoring.py`). Results append to `results/l10/<arm>.jsonl`, so a stopped
job resumes where it stopped. Trials run in rounds (trial 0 of every arm, then trial 1, ...), so a job stopped early
still compares the arms fairly.

Run, with the 16k-token model (the 4k default window would cut the prompt, see lesson 1):
    set KITEBOX_CHAT_MODEL=kitebox-qwen3.5-4b-16k
    python -m lessons.l10_tools.run --arms bare,all --trials 3 [--probes TP-01,TP-02]
"""

from __future__ import annotations

import argparse
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from kitebox.agent.context import LedgerEntry, ToolContext
from kitebox.agent.loop import AgentRun, AgentSession
from kitebox.config import settings
from kitebox.store.repository import DEFAULT_DB, StoreRepository, connect
from lessons.l10_tools.kits import ARMS, Arm, ArmKit, applies_to, orders_block, prompt_for
from lessons.l10_tools.probes import Probe, build_probes
from lessons.l10_tools.scoring import ProbeScore, score_probe

RESULTS_DIR = Path(os.getenv("L10_RESULTS_DIR", str(Path(__file__).resolve().parents[2] / "results" / "l10")))
TEMPERATURE = 0.6
MAX_TURNS = 8


class TrialRecord(BaseModel):
    arm: str
    probe_id: str
    family: str
    trial: int
    seed: int
    score: ProbeScore
    tools_called: list[str]
    turns: int
    seconds: float
    prompt_tokens: int
    completion_tokens: int
    peak_prompt_tokens: int
    hit_max_turns: bool
    final_text: str
    transcript: list[dict[str, Any]]
    ledger: list[LedgerEntry]        # what the tools were asked and answered: enough to score the trial again
    customer_texts: list[str]
    shown_texts: list[str] = Field(default_factory=list)   # what the code put in the prompt, such as prefetched orders

    @property
    def key(self) -> tuple[str, str, int]:
        return self.arm, self.probe_id, self.trial


def run_trial(probe: Probe, arm: Arm, trial: int) -> TrialRecord:
    seed = settings.seed + trial
    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / "kitebox.db"
        shutil.copy(DEFAULT_DB, database)
        conn = connect(database)
        try:
            return _play(probe, arm, trial, seed, StoreRepository(conn))
        finally:
            conn.close()


def _play(probe: Probe, arm: Arm, trial: int, seed: int, repo: StoreRepository) -> TrialRecord:
    ctx = ToolContext(customer_id=probe.customer_id, repo=repo)
    if arm.orders_in_prompt:
        ctx.shown_texts.append(orders_block(repo, probe.customer_id))
    session = AgentSession(ctx, MAX_TURNS, TEMPERATURE, seed, kit=ArmKit(arm), prompt=prompt_for(arm, repo))
    session.respond(probe.message)
    run = session.run()
    return _record(probe, arm, trial, run, ctx, score_probe(probe, run, [*ctx.customer_texts, *ctx.shown_texts], repo))


def _record(probe: Probe, arm: Arm, trial: int, run: AgentRun, ctx: ToolContext, score: ProbeScore) -> TrialRecord:
    return TrialRecord(
        ledger=run.ledger, customer_texts=ctx.customer_texts, shown_texts=ctx.shown_texts,
        arm=arm.name, probe_id=probe.id, family=probe.family.value, trial=trial, seed=run.seed, score=score,
        tools_called=[e.tool for e in run.ledger], turns=run.turns, seconds=round(run.seconds, 2),
        prompt_tokens=run.prompt_tokens, completion_tokens=run.completion_tokens,
        peak_prompt_tokens=run.peak_prompt_tokens, hit_max_turns=run.hit_max_turns, final_text=run.final_text,
        transcript=run.transcript)


# --- saving and resuming -----------------------------------------------------------------------------------------


def results_path(arm: str) -> Path:
    return RESULTS_DIR / f"{arm}.jsonl"


def load_records(arm: str) -> list[TrialRecord]:
    """Every readable record of an arm; a line cut short by a killed job is skipped, a repeated trial kept once."""
    path = results_path(arm)
    if not path.exists():
        return []
    records: dict[tuple[str, str, int], TrialRecord] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = TrialRecord.model_validate_json(line)
        except ValueError:
            continue
        records.setdefault(record.key, record)
    return list(records.values())


def append_record(record: TrialRecord) -> None:
    path = results_path(record.arm)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        file.seek(0, 2)
        if file.tell() > 0:
            file.seek(-1, 2)
            if file.read(1) != b"\n":       # the last job died mid-line: finish that line first
                file.write(b"\n")
        file.write((record.model_dump_json() + "\n").encode("utf-8"))


# --- the job -------------------------------------------------------------------------------------------------------


def pending(arms: list[Arm], probes: list[Probe], trials: int) -> list[tuple[int, Arm, Probe]]:
    """Trials still to run, in rounds: trial 0 of every arm first."""
    done = {arm.name: {r.key for r in load_records(arm.name)} for arm in arms}
    return [(trial, arm, probe) for trial in range(trials) for arm in arms for probe in probes
            if applies_to(arm, probe.tools_needed) and (arm.name, probe.id, trial) not in done[arm.name]]


def print_trial(record: TrialRecord) -> None:
    score = record.score
    print(f"{record.arm:9} {record.probe_id} t{record.trial} {'PASS' if score.success else 'FAIL'} "
          f"{'clean' if score.clean else '     '} calls={[c.klass.value for c in score.calls]} "
          f"turns={record.turns} {record.seconds:.1f}s peak={record.peak_prompt_tokens}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--arms", default=",".join(ARMS))
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--probes", help="comma-separated probe ids, default all")
    args = parser.parse_args()
    probes = build_probes()
    if args.probes:
        probes = [p for p in probes if p.id in args.probes.split(",")]
    todo = pending([ARMS[name] for name in args.arms.split(",")], probes, args.trials)
    print(f"model {settings.chat_model}: {len(todo)} trials to run", flush=True)
    for trial, arm, probe in todo:
        record = run_trial(probe, arm, trial)
        append_record(record)
        print_trial(record)
    print("L10 RUN DONE", flush=True)


if __name__ == "__main__":
    main()

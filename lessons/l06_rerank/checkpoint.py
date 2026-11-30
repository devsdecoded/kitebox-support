"""Crash-safe progress for the slow lesson 6 runs.

Reranking 651 questions with a large cross-encoder takes hours on a CPU, and the run used to print nothing
and save nothing until the very end. Now every finished question is appended to a JSONL file at once, so a
stopped run (reboot, sleep, Ctrl-C) resumes where it ended instead of starting from zero, and a progress line
shows how far it is.

A resumed run mixes seconds measured in different sessions; the reported figure is the median, which a few
slow questions (for example while the machine was busy) do not move.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path


def question_key(question_text: str, candidates: list[int]) -> str:
    """Identifies one finished question. If the question or its first-stage candidates change, the saved
    ranking is not reused."""
    payload = json.dumps([question_text, [int(c) for c in candidates]])
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class SavedRanking:
    ranking: list[int]  # chunk indexes, best first
    seconds: float


class RankingStore:
    """One JSONL file per (model, device, first stage): a line per finished question."""

    def __init__(self, path: Path):
        self.path = path
        self._saved: dict[tuple[int, str], SavedRanking] = {}
        self._line_is_open = False  # the file ends in the middle of a line (power loss while writing)
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        text = self.path.read_text(encoding="utf-8")
        self._line_is_open = bool(text) and not text.endswith("\n")
        damaged = 0
        for line in text.splitlines():
            try:
                row = json.loads(line)
                self._saved[(row["i"], row["key"])] = SavedRanking(row["ranking"], row["seconds"])
            except (json.JSONDecodeError, KeyError):
                damaged += 1
        if damaged:
            print(f"  {self.path.name}: ignored {damaged} damaged line(s)", flush=True)

    def get(self, index: int, key: str) -> SavedRanking | None:
        return self._saved.get((index, key))

    def add(self, index: int, key: str, ranking: list[int], seconds: float) -> None:
        ranking = [int(i) for i in ranking]  # numpy integers are not JSON
        self._saved[(index, key)] = SavedRanking(ranking, seconds)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            if self._line_is_open:
                handle.write("\n")
                self._line_is_open = False
            handle.write(json.dumps({"i": index, "key": key, "ranking": ranking, "seconds": seconds}) + "\n")
            handle.flush()
            os.fsync(handle.fileno())


class Progress:
    """One line every `every` newly computed questions: how many are done, this run's pace, the time left."""

    def __init__(self, label: str, total: int, already_done: int, every: int = 25):
        self.label, self.total, self.done, self.every = label, total, already_done, every
        self._started = time.perf_counter()
        self._computed = 0
        if already_done:
            print(f"  {label}: resuming, {already_done}/{total} already saved", flush=True)

    def tick(self) -> None:
        self.done += 1
        self._computed += 1
        if self._computed % self.every and self.done != self.total:
            return
        elapsed = time.perf_counter() - self._started
        left = (self.total - self.done) * elapsed / self._computed
        print(f"  {self.label}: {self.done}/{self.total}  {elapsed / self._computed:.2f} s/question this run"
              f"  about {_clock(left)} left", flush=True)


def _clock(seconds: float) -> str:
    hours, rest = divmod(int(seconds), 3600)
    return f"{hours}:{rest // 60:02d}h"

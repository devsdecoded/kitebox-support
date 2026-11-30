"""Lesson 9: the same nearest-chunk search sent to Postgres with pgvector, one arm at a time.

`variants.py` holds the table, the indexes, the filters and the arms as SQL text. This module loads the 1,912 chunks and
their saved vectors (lesson 4's chunks, cached embeddings, no model call), then for every arm and filter asks every
question and records the rows returned, the recall against the exact arm, the time and the plan Postgres chose.
A second stage deletes rows and counts what a query returns before and after VACUUM.

Postgres comes from the image pgvector/pgvector:0.8.7-pg17 on 127.0.0.1 (not "localhost", which costs 2 s per connection here):
    docker run -d --name kitebox-l09-pgvector --memory=1536m -p 127.0.0.1:55439:5432 \
        -e POSTGRES_PASSWORD=l09-local-only -e POSTGRES_DB=kitebox pgvector/pgvector:0.8.7-pg17

Run (from repo/):
    uv run --no-project --python 3.12 --with "psycopg[binary]" --with numpy==2.5.4 --with pydantic==2.14.3 \
        --with pyyaml==6.0.3 --with nltk python -u -m lessons.l09_pgvector.run
"""

from __future__ import annotations

import json
import os
import random
import re
import statistics
import time
from pathlib import Path

import numpy as np
import psycopg

from evals.dataset import Question, load_all_golden
from kitebox.corpus import load_corpus
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.experiment import cached_embed
from lessons.l09_pgvector import variants as v

DSN = os.getenv("KITEBOX_L09_DSN", "postgresql://postgres:l09-local-only@127.0.0.1:55439/kitebox")
K = 10
EMBEDDER = "qwen3-embedding:0.6b"
RESULTS = Path(__file__).resolve().parents[2] / "results" / "l09"
INDEX_NAME = re.compile(r"CREATE INDEX (\w+) ")
INSERT = ("INSERT INTO chunks (id, doc_id, region, status, model, content, embedding) "
          "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)")
DELETED_SHARES = (0.5, 0.8, 0.9)
SEED = 7


def plan_nodes(plan: dict) -> list[str]:
    """Every node of an EXPLAIN (FORMAT JSON) plan, top first: its type, and "using <index>" when it reads an index."""
    label = plan["Node Type"] + (f" using {plan['Index Name']}" if "Index Name" in plan else "")
    return [label] + [node for child in plan.get("Plans", []) for node in plan_nodes(child)]


def reads_an_index(nodes: list[str]) -> bool:
    return any(" using " in node for node in nodes)


def summarize(found: list[list[str]], reference: list[list[str]], milliseconds: list[float]) -> dict:
    """What one arm did on one filter: how many rows it returned, how many of the exact arm's rows it found, how long it took."""
    counts = [len(ids) for ids in found]
    recalls = [v.recall(ids, ref) for ids, ref in zip(found, reference, strict=True)]
    return {"queries": len(found), "rows_mean": round(statistics.fmean(counts), 2), "rows_min": min(counts),
            "short": sum(c < K for c in counts), "empty": sum(c == 0 for c in counts),
            "recall_mean": round(statistics.fmean(recalls), 4), "ms_median": round(statistics.median(milliseconds), 2)}


class Database:
    """The one connection, with the few things the run does to it."""

    def __init__(self, dsn: str = DSN) -> None:
        self.conn = psycopg.connect(dsn, autocommit=True)

    def versions(self) -> dict:
        server = self.conn.execute("SELECT version()").fetchone()[0].split(",")[0]
        extension = self.conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
        return {"postgres": server, "pgvector": extension[0] if extension else None, "psycopg": psycopg.__version__}

    def reset_table(self, dimensions: int) -> None:
        self.conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        self.conn.execute("DROP TABLE IF EXISTS chunks")
        self.conn.execute(v.TABLE.format(dimensions=dimensions))

    def load(self, chunks: list[s.Chunk], vectors: np.ndarray) -> None:
        rows = [(c.id, c.doc_id, c.region, c.status, EMBEDDER, c.text, v.vector_literal(vec.tolist()))
                for c, vec in zip(chunks, vectors, strict=True)]
        with self.conn.transaction(), self.conn.cursor() as cursor:
            cursor.executemany(INSERT, rows)
        self.conn.execute("ANALYZE chunks")

    def set_indexes(self, wanted: tuple[str, ...]) -> None:
        """Exactly the wanted indexes exist, so an arm cannot borrow another arm's index."""
        for ddl in v.INDEXES.values():
            self.conn.execute(f"DROP INDEX IF EXISTS {INDEX_NAME.match(ddl).group(1)}")
        for name in wanted:
            self.conn.execute(v.INDEXES[name])
        self.conn.execute("ANALYZE chunks")

    def search(self, arm: v.Arm, where: str, query_vector: list[float]) -> tuple[list[str], float]:
        *settings, query = arm.statements(where)
        start = time.perf_counter()
        with self.conn.transaction():
            for statement in settings:
                self.conn.execute(statement)
            rows = self.conn.execute(query, {"q": v.vector_literal(query_vector), "k": K}).fetchall()
        return [row[0] for row in rows], (time.perf_counter() - start) * 1000

    def explain(self, arm: v.Arm, where: str, query_vector: list[float]) -> list[str]:
        *settings, query = arm.statements(where)
        with self.conn.transaction():
            for statement in settings:
                self.conn.execute(statement)
            row = self.conn.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query,
                                    {"q": v.vector_literal(query_vector), "k": K}).fetchone()
        return plan_nodes(row[0][0]["Plan"])


class Questions:
    """The 645 single messages with their query vectors, and which of them an EU customer would have asked."""

    def __init__(self) -> None:
        self.items: list[Question] = load_all_golden()
        self.vectors = cached_embed([q.q for q in self.items], "query", cache_only=True)

    def subset(self, filter_name: str) -> list[int]:
        """The unfiltered search is asked every question; the two EU filters only the questions from EU customers."""
        if filter_name == "none":
            return list(range(len(self.items)))
        return [i for i, q in enumerate(self.items) if q.region == "eu"]


def measure_cell(db: Database, arm: v.Arm, where: str, questions: Questions, subset: list[int]) -> tuple[dict, list[float]]:
    found, times = {}, []
    for i in subset:
        ids, ms = db.search(arm, where, questions.vectors[i].tolist())
        found[questions.items[i].id] = ids
        times.append(ms)
    return found, times


def run_arms(db: Database, questions: Questions) -> dict:
    exact: dict[tuple[str, str], list[str]] = {}
    cells: dict[str, dict] = {}
    for name in ["exact", *[a for a in v.ARMS if a != "exact"]]:
        arm = v.ARMS[name]
        db.set_indexes(arm.indexes)
        for filter_name, where in v.FILTERS.items():
            subset = questions.subset(filter_name)
            found, times = measure_cell(db, arm, where, questions, subset)
            if name == "exact":
                exact.update({(filter_name, qid): ids for qid, ids in found.items()})
            reference = [exact[(filter_name, qid)] for qid in found]
            plan = db.explain(arm, where, questions.vectors[subset[0]].tolist())
            cell = summarize(list(found.values()), reference, times) | {"plan": plan, "reads_an_index": reads_an_index(plan)}
            cells[f"{name} | {filter_name}"] = cell | {"ids": found}
            print(f"  {name:22s} {filter_name:11s} rows {cell['rows_mean']:5.2f} short {cell['short']:3d}/{cell['queries']:3d} "
                  f"recall {cell['recall_mean']:.3f} {cell['ms_median']:6.2f} ms  index: {cell['reads_an_index']}", flush=True)
    return cells


def count_rows(db: Database, questions: Questions) -> dict:
    """Rows returned by the plain index search (iterative scans off) for every question, unfiltered."""
    found, times = measure_cell(db, v.ARMS["hnsw"], v.FILTERS["none"], questions, questions.subset("none"))
    counts = [len(ids) for ids in found.values()]
    return {"rows_mean": round(statistics.fmean(counts), 2), "short": sum(c < K for c in counts),
            "empty": sum(c == 0 for c in counts), "ms_median": round(statistics.median(times), 2)}


def run_freshness(db: Database, chunks: list[s.Chunk], vectors: np.ndarray, questions: Questions) -> list[dict]:
    """Delete a share of the rows, count what a query returns, VACUUM, count again. Autovacuum is off for the table so
    the count before is the state between the delete and whatever vacuum Postgres would run later."""
    out = []
    for share in DELETED_SHARES:
        db.reset_table(vectors.shape[1])
        db.conn.execute("ALTER TABLE chunks SET (autovacuum_enabled = false)")
        db.load(chunks, vectors)
        db.set_indexes(("hnsw",))
        doomed = random.Random(SEED).sample([c.id for c in chunks], round(share * len(chunks)))
        db.conn.execute("DELETE FROM chunks WHERE id = ANY(%s)", (doomed,))
        before = count_rows(db, questions)
        db.conn.execute("VACUUM chunks")
        after = count_rows(db, questions)
        threshold = 50 + 0.2 * len(chunks)  # autovacuum_vacuum_threshold + scale_factor * rows, the defaults
        out.append({"deleted_share": share, "deleted": len(doomed), "autovacuum_would_start_above": threshold,
                    "before_vacuum": before, "after_vacuum": after})
        print(f"  deleted {share:.0%} ({len(doomed)}): before VACUUM {before}  after {after}", flush=True)
    return out


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    chunks = [c for d in load_corpus() for c in s.chosen(d)]
    vectors = cached_embed([c.text for c in chunks], "document", cache_only=True)
    questions, db = Questions(), Database()
    db.reset_table(vectors.shape[1])
    db.load(chunks, vectors)
    shares = {r: round(sum(c.region == r for c in chunks) / len(chunks), 4) for r in sorted({c.region for c in chunks})}
    report = {"versions": db.versions(), "k": K, "chunks": len(chunks), "dimensions": int(vectors.shape[1]),
              "region_share": shares, "questions": len(questions.items), "eu_questions": len(questions.subset("eu-only"))}
    print(json.dumps(report), flush=True)
    report["arms"] = run_arms(db, questions)
    report["freshness"] = run_freshness(db, chunks, vectors, questions)
    (RESULTS / "run.json").write_text(json.dumps(report), encoding="utf-8")
    print("L09 RUN DONE", flush=True)


if __name__ == "__main__":
    main()

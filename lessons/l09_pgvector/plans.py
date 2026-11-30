"""Lesson 9, the plan Postgres chooses.

1. Does a partial index (WHERE region = 'eu') still work when the filter value is a query parameter, bound or prepared?
2. At what table size does the planner use the HNSW index for a filter that keeps about 2% of the rows, and does a btree
   index on the filter column change that?

Part 2 grows the real table with random vectors that follow the real region mix. A plan depends on row counts, the share
of rows a filter keeps and the size of the indexes, not on what the vectors say, so the padding answers the planner
question. It says nothing about recall: rows returned and recall are measured only on the real chunks (run.py).

Run (from repo/, Postgres as in run.py):
    uv run --no-project --python 3.12 --with "psycopg[binary]" --with httpx==0.28.1 --with numpy==2.5.4 \
        --with pydantic==2.14.3 --with pyyaml==6.0.3 --with nltk python -u -m lessons.l09_pgvector.plans
"""

from __future__ import annotations

import json
import time

import numpy as np

from evals.dataset import load_all_golden
from kitebox.corpus import load_corpus
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.experiment import cached_embed
from lessons.l09_pgvector import variants as v
from lessons.l09_pgvector.run import RESULTS, Database, K, plan_nodes, reads_an_index

SIZES = (1912, 5000, 20000, 50000)
PAD = """INSERT INTO chunks (id, doc_id, region, status, model, content, embedding)
SELECT 'pad-' || g, 'pad', CASE WHEN r < %(eu)s THEN 'eu' WHEN r < %(eu)s + %(us)s THEN 'us' ELSE 'all' END,
       'current', 'padding', 'padding', ARRAY(SELECT random() - 0.5 + 0 * s.g FROM generate_series(1, %(dims)s::int))::real[]::vector
FROM (SELECT g, random() AS r FROM generate_series(%(first)s::int, %(last)s::int) AS g) AS s"""
BY_PARAMETER = "SELECT id FROM chunks WHERE region = %(region)s ORDER BY embedding <=> %(q)s::vector LIMIT %(k)s"
PREPARE = "PREPARE nearest_in_region (text, vector, int) AS SELECT id FROM chunks WHERE region = $1 ORDER BY embedding <=> $2 LIMIT $3"


def explain(db: Database, statements: list[str], query: str, params: dict) -> list[str]:
    """The plan only (no ANALYZE), after the given SET LOCAL statements, as the list of its nodes."""
    with db.conn.transaction():
        for statement in statements:
            db.conn.execute(statement)
        row = db.conn.execute("EXPLAIN (FORMAT JSON) " + query, params).fetchone()
    return plan_nodes(row[0][0]["Plan"])


def partial_index_plans(db: Database, query_vector: list[float]) -> dict[str, list[str]]:
    """Only the partial HNSW index exists and sequential scans are off, so the plan shows whether the index is usable."""
    db.set_indexes(("hnsw-eu",))
    force = ["SET LOCAL enable_seqscan = off", "SET LOCAL hnsw.iterative_scan = off"]
    literal = v.NEAREST.format(where=v.FILTERS["eu-only"])
    q = {"q": v.vector_literal(query_vector), "k": K}
    plans = {"filter written as a literal": explain(db, force, literal, q),
             "filter bound as a parameter": explain(db, force, BY_PARAMETER, q | {"region": "eu"})}
    db.conn.execute(PREPARE)
    execute = f"EXECUTE nearest_in_region('eu', '{v.vector_literal(query_vector)}'::vector, {K})"
    for mode in ("force_custom_plan", "force_generic_plan"):
        with db.conn.transaction():
            for statement in [*force, f"SET LOCAL plan_cache_mode = {mode}"]:
                db.conn.execute(statement)
            row = db.conn.execute("EXPLAIN (FORMAT JSON) " + execute).fetchone()
        plans[f"prepared statement, {mode}"] = plan_nodes(row[0][0]["Plan"])
    db.conn.execute("DEALLOCATE nearest_in_region")
    return plans


def pad_to(db: Database, size: int, shares: dict[str, float], dimensions: int) -> None:
    have = db.conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    if size > have:
        db.conn.execute(PAD, {"eu": shares["eu"], "us": shares["us"], "dims": dimensions, "first": have, "last": size - 1})
        db.conn.execute("ANALYZE chunks")


def planner_choice(db: Database, query_vector: list[float]) -> dict:
    """What the planner picks for the EU-only filter with its own settings (the arm hnsw-planner)."""
    arm = v.ARMS["hnsw-planner"]
    *settings, query = arm.statements(v.FILTERS["eu-only"])
    nodes = explain(db, settings, query, {"q": v.vector_literal(query_vector), "k": K})
    return {"plan": nodes, "uses_hnsw": any(n.endswith("using chunks_hnsw") for n in nodes), "reads_an_index": reads_an_index(nodes)}


def by_table_size(db: Database, shares: dict[str, float], dimensions: int, query_vector: list[float]) -> list[dict]:
    db.conn.execute("SET maintenance_work_mem = '768MB'")
    out = []
    for size in SIZES:
        pad_to(db, size, shares, dimensions)
        started = time.perf_counter()
        db.set_indexes(("hnsw",))
        built = round(time.perf_counter() - started, 1)
        row = {"rows": size, "hnsw build seconds": built, "hnsw only": planner_choice(db, query_vector)}
        db.conn.execute(v.INDEXES["region"])
        db.conn.execute("ANALYZE chunks")
        row["hnsw and a btree on region"] = planner_choice(db, query_vector)
        out.append(row)
        print(f"  {size:6d} rows: hnsw only -> {row['hnsw only']['plan']} | with btree -> {row['hnsw and a btree on region']['plan']}", flush=True)
    return out


def main() -> None:
    chunks = [c for d in load_corpus() for c in s.chosen(d)]
    vectors = cached_embed([c.text for c in chunks], "document", cache_only=True)
    questions = load_all_golden()
    qvectors = cached_embed([q.q for q in questions], "query", cache_only=True)
    eu_query = qvectors[next(i for i, q in enumerate(questions) if q.region == "eu")].tolist()
    shares = {r: sum(c.region == r for c in chunks) / len(chunks) for r in ("eu", "us")}
    db = Database()
    db.reset_table(vectors.shape[1])
    db.load(chunks, vectors)
    report = {"versions": db.versions(), "partial index": partial_index_plans(db, eu_query)}
    for name, nodes in report["partial index"].items():
        print(f"  partial index, {name}: {nodes}", flush=True)
    report["by table size (padded with random vectors in the real region mix)"] = by_table_size(db, shares, int(vectors.shape[1]), eu_query)
    (RESULTS / "plans.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("L09 PLANS DONE", flush=True)


if __name__ == "__main__":
    np.random.seed(0)
    main()

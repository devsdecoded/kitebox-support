"""Lesson 9: the same search moved from numpy into Postgres with pgvector, built in ONE place.

Every arm asks the same question of the same table: the k chunks nearest to a query vector, among the rows a filter allows.
Only the way Postgres is told to find them changes. Nothing here talks to a database: this module holds the table, the
indexes, the filters and the arms as SQL text, so they can be read and tested without one. `run.py` (to write) sends them.

Read on pgvector's own pages on 2026-11-27 (out/review/ai-course-l09/sources/notes.md):
- "With approximate indexes, filtering is applied *after* the index is scanned. If a condition matches 10% of rows, with HNSW
  and the default `hnsw.ef_search` of 40, only 4 rows will match on average."
- src/hnswscan.c at v0.8.7: the first search returns `hnsw_ef_search` candidates, a scan with iterative scans off ends there,
  each resume takes another batch of `hnsw_ef_search`, and strict order skips a later row that is closer than the last one sent.
"""

from __future__ import annotations

from dataclasses import dataclass

TABLE = """CREATE TABLE chunks (
    id text PRIMARY KEY,
    doc_id text NOT NULL,
    region text NOT NULL,
    status text NOT NULL,
    model text NOT NULL,
    content text NOT NULL,
    embedding vector({dimensions}) NOT NULL
)"""

# name -> DDL. The filter of a partial index must be written as a literal, exactly as the query writes it.
INDEXES = {
    "hnsw": "CREATE INDEX chunks_hnsw ON chunks USING hnsw (embedding vector_cosine_ops)",
    "region": "CREATE INDEX chunks_region ON chunks (region)",
    "hnsw-eu": "CREATE INDEX chunks_hnsw_eu ON chunks USING hnsw (embedding vector_cosine_ops) WHERE (region = 'eu')",
}

# name -> WHERE clause. "eu-only" is the selective one (about 2% of the rows); "eu-and-all" is what an EU customer really
# needs (EU pages and pages for every region) and matches almost every row, so the trap should NOT show there.
FILTERS = {
    "none": "TRUE",
    "eu-only": "region = 'eu'",
    "eu-and-all": "region IN ('eu', 'all')",
}

NEAREST = """SELECT id, embedding <=> %(q)s::vector AS distance
FROM chunks
WHERE {where}
ORDER BY embedding <=> %(q)s::vector
LIMIT %(k)s"""

# pgvector's README: with relaxed ordering "you can use a materialized CTE to get strict ordering"; "+ 0" is "needed for Postgres 17+".
NEAREST_RESORTED = """WITH relaxed_results AS MATERIALIZED (
    SELECT id, embedding <=> %(q)s::vector AS distance
    FROM chunks
    WHERE {where}
    ORDER BY distance
    LIMIT %(k)s
)
SELECT * FROM relaxed_results ORDER BY distance + 0"""


@dataclass(frozen=True)
class Arm:
    """One way of asking: the settings for this transaction (SET LOCAL), the indexes it needs, and the query text."""

    settings: tuple[str, ...]
    indexes: tuple[str, ...]
    query: str = NEAREST

    def statements(self, where: str) -> list[str]:
        """What is sent inside one transaction, in order: every setting, then the query with its filter."""
        return [*self.settings, self.query.format(where=where)]


USE_INDEX = "SET LOCAL enable_seqscan = off"  # README: "You can encourage the planner to use an index"
DEFAULT_EF = "SET LOCAL hnsw.ef_search = 40"  # the default, written out so a server setting cannot change the lesson

ARMS = {
    # README, monitoring recall: "SET LOCAL enable_indexscan = off; -- use exact search". This is the reference list.
    "exact": Arm(("SET LOCAL enable_indexscan = off", "SET LOCAL enable_bitmapscan = off"), ()),
    # The same index, but Postgres chooses the plan itself: on a small table it may not use the index at all.
    "hnsw-planner": Arm((DEFAULT_EF, "SET LOCAL hnsw.iterative_scan = off"), ("hnsw",)),
    "hnsw": Arm((USE_INDEX, DEFAULT_EF, "SET LOCAL hnsw.iterative_scan = off"), ("hnsw",)),
    "hnsw-ef-200": Arm((USE_INDEX, "SET LOCAL hnsw.ef_search = 200", "SET LOCAL hnsw.iterative_scan = off"), ("hnsw",)),
    "hnsw-strict": Arm((USE_INDEX, DEFAULT_EF, "SET LOCAL hnsw.iterative_scan = strict_order"), ("hnsw",)),
    "hnsw-relaxed": Arm((USE_INDEX, DEFAULT_EF, "SET LOCAL hnsw.iterative_scan = relaxed_order"), ("hnsw",)),
    "hnsw-relaxed-resorted": Arm((USE_INDEX, DEFAULT_EF, "SET LOCAL hnsw.iterative_scan = relaxed_order"), ("hnsw",), NEAREST_RESORTED),
    "filter-index": Arm(("SET LOCAL hnsw.iterative_scan = off",), ("region",)),
    "partial-hnsw": Arm((USE_INDEX, DEFAULT_EF, "SET LOCAL hnsw.iterative_scan = off"), ("hnsw-eu",)),
}


def expected_rows(ef_search: int, share: float, limit: int) -> float:
    """Rows a filtered HNSW query returns on average with iterative scans off: the index hands over `ef_search` candidates,
    the filter keeps `share` of them, and the query never gets more than `limit`. The README's own case: 40 and 10% give 4."""
    if not 0 <= share <= 1:
        raise ValueError(f"share is a fraction between 0 and 1, got {share}")
    return min(float(limit), ef_search * share)


def vector_literal(values: list[float]) -> str:
    """A vector as pgvector reads it in text form: [0.1,0.2,0.3]."""
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


def recall(found: list[str], reference: list[str]) -> float:
    """The share of the exact search's rows that an approximate arm also returned (README: "Monitor recall by comparing
    results from approximate search with exact search")."""
    if not reference:
        return 1.0
    return len(set(found) & set(reference)) / len(reference)

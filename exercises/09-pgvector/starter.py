"""Exercise 09 starter: a filtered nearest-neighbour search that returns too few rows.

pgvector's HNSW index hands the database a fixed number of candidates (`hnsw.ef_search`, 40 by default), nearest first,
and Postgres applies the WHERE filter and the LIMIT AFTER that. So a filter that keeps few of the candidates, or
candidates that are dead rows, leave the query short. No database is needed here: a "table" is a list of row ids ranked
by distance from the question, nearest first, and a "filter" is the set of ids that are alive and pass it.
"""


def expected_rows(ef_search: int, share: float, limit: int) -> float:
    """Rows a filtered query returns on average when the index hands over `ef_search` candidates and the filter keeps
    `share` of them (a fraction between 0 and 1). The query never returns more than `limit`.

    The README's own case: 40 candidates and a share of 10% give 4.0 rows. A share outside 0 to 1 is a mistake: raise
    ValueError.
    """
    raise NotImplementedError("your code here")


def filtered_search(ranked: list[str], keep: set[str], limit: int, ef_search: int = 40,
                    iterative: bool = False, max_scan_tuples: int = 20000) -> list[str]:
    """The ids a filtered query returns, nearest first.

    `ranked` holds every row id of the table, nearest to the question first, dead rows included. `keep` holds the ids
    that are alive and pass the filter.
    iterative False: the index looks at the nearest `ef_search` rows only; the filter is applied to those and at most
                     `limit` of the survivors are returned.
    iterative True:  the index keeps looking further down the list, `ef_search` rows at a time, until `limit` rows have
                     passed the filter, the list ends, or `max_scan_tuples` rows have been looked at in total.
    Treat `max_scan_tuples` as the number of nearest rows the scan may look at in total.
    """
    raise NotImplementedError("your code here")


def dead_row_line(ef_search: int, limit: int) -> float:
    """The share of dead rows above which an unfiltered query starts to return fewer than `limit` rows, if the dead rows
    are spread evenly: the index hands over `ef_search` candidates, the dead ones are dropped afterwards, and the
    query is short once fewer than `limit` of the candidates are alive. With `ef_search` 40 and `limit` 10 that is
    0.75. When `limit` is `ef_search` or more, even one dead row is too many, so the line is 0.0.
    """
    raise NotImplementedError("your code here")


def recall(found: list[str], reference: list[str]) -> float:
    """The share of the exact search's rows (`reference`) that the approximate search also returned. Extra rows in
    `found` do not count for or against it. An empty reference is perfectly recalled: 1.0.
    """
    raise NotImplementedError("your code here")


def index_names(plan: dict) -> list[str]:
    """The names of the indexes a query plan reads, top node first.

    `plan` is the "Plan" object of EXPLAIN (FORMAT JSON): {"Node Type": "Limit", "Plans": [child, ...]}, and a node
    that reads an index also has "Index Name". An empty list means the planner chose to read the whole table, which is
    what happens on a small table even when an HNSW index exists, and then nothing above happens at all.
    """
    raise NotImplementedError("your code here")

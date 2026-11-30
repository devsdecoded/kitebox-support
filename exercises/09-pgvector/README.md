# Exercise 09: why a filtered vector search comes back short

pgvector's HNSW index does not search "the rows that pass your filter". It hands Postgres a fixed number of the nearest
rows (`hnsw.ef_search`, 40 by default), and Postgres applies the `WHERE` filter and the `LIMIT` to those. A filter that
keeps few of them, or candidates that are deleted rows not yet vacuumed, leave the query with fewer rows than its
`LIMIT`, and nothing raises an error. No database is needed here: a "table" is a list of row ids ranked by distance
from the question, nearest first, and a "filter" is the set of ids that are alive and pass it.

1. Open `starter.py` and write `expected_rows(ef_search, share, limit)`: the rows a filtered query returns on average
   when the index hands over `ef_search` candidates and the filter keeps `share` of them. The README's own case is 40
   candidates and 10% giving 4 rows.
2. Write `filtered_search(ranked, keep, limit, ef_search, iterative, max_scan_tuples)`: the ids a query returns with
   iterative scans off (the nearest `ef_search` rows only) and on (it keeps looking, `ef_search` rows at a time, until
   `limit` rows have passed, the list ends or `max_scan_tuples` rows have been looked at).
3. Write `dead_row_line(ef_search, limit)`: the share of dead rows above which an unfiltered query starts to come
   back short.
4. Write `recall(found, reference)`: how much of the exact answer an approximate search found. A search can return
   10 rows and still miss part of the exact answer.
5. Write `index_names(plan)`: which indexes a query plan from `EXPLAIN (FORMAT JSON)` reads. An empty list means
   the planner read the whole table, and then the index, its settings and the trap never come into play.
6. Run `pytest exercises/09-pgvector` until it passes. The tests check each answer against steps written out in their
   comments.
7. Try it on the real data. This part needs Docker (about 4 minutes, no model): start Postgres as in the header of
   `lessons/l09_pgvector/run.py`, then run `python -m lessons.l09_pgvector.run`; it writes `results/l09/run.json`.
   The table holds 1,912 chunks, the filter `region = 'eu'` keeps 2.25% of them, and 86 of the 645 questions come from
   EU customers. With the index in use, iterative scans off and the default `ef_search` of 40, 60 of the 86 questions
   return fewer than 10 rows (4.66 on average) and the rows found are 45.5% of the exact answer. `ef_search` 200
   helps only partly (6.97 rows, 36 short). Iterative scans, strict or relaxed, return 10 rows for all 86 (recall 0.965
   and 0.972), and so do a btree index on `region` (recall 1.000) and a partial index `WHERE region = 'eu'` (0.971).
   Your `expected_rows` gives 0.9 rows, not 4.66: it assumes the rows that pass are spread evenly over the
   candidates, and here they are not, because an EU customer's question lands near EU chunks (5.49 of the nearest 40
   on average). Deleting rows without a vacuum shows nothing until more than 75% are dead (80% deleted: 7.86
   rows, 90%: 4.22) and `VACUUM` brings back 10, which is your `dead_row_line(40, 10)`.
8. Run `python -m lessons.l09_pgvector.plans` and read what Postgres chose. Left to choose, with only the HNSW index,
   it read the whole table (`Seq Scan`) for the EU filter at 1,912, 5,000, 20,000 and 50,000 rows (the larger tables
   padded with random vectors in the real region mix, which says something about the plan and nothing about recall),
   and used the btree index once one existed. A partial index was usable when the filter was written as a literal,
   bound as a parameter, or run by a prepared statement with a custom plan, and was not usable in a generic plan.
   Your `index_names` is how you tell, from a plan, which of these happened.

After trying the exercise, compare your implementation with [the worked solution](answer_key.py).

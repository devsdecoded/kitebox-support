# Exercise 05: keywords and meaning, together

Embeddings find texts that mean the same thing, but they blur exact strings: an error code or a model number looks like
any other code. Keyword search (BM25) is the opposite. You will write the pieces of a hybrid search: BM25 scoring, the
merge of two rankings by their places (reciprocal rank fusion), and the merge of two scored lists by a weight (score fusion).

1. Open `starter.py` and write `bm25_scores(query, documents)`: one score per document, with k1 = 1.2 and b = 0.75.
   The docstring gives the formula step by step. The course tokenizer (`tokenize`) is already in the file.
2. Write `reciprocal_rank_fusion(rankings, k=60)`: merge several rankings by giving each document `1 / (k + rank)` from
   every ranking it appears in.
3. Write `score_fusion(meaning, words, weight=0.75)`: scale each list's scores from 0 to 1 on its own (min-max), then
   add `weight * meaning + (1 - weight) * words`.
4. Run `pytest exercises/05-hybrid` until it passes. The tests check your numbers against arithmetic worked out by hand in
   comments in the test file, and include an error code (`E-4021`) that a toy embedding ranking buries at the bottom
   and BM25 puts first. When they pass, change the weight in the score-fusion tests and watch the order change.
5. Try it on the real data, with no model needed (it reads saved embeddings): `python -m lessons.l05_hybrid.budget`.
   Every method gets the same prompt budget of help-center text, as in lesson 4, and a question counts as solved when
   its proof line is fully inside. With lesson 4's chunks (Markdown sections with their heading path), at 4,000
   characters, embeddings alone solve 382 of 651 questions, BM25 alone 309, and the RRF merge 369
   (-2.0 points, interval -4.9 to +0.8). Score fusion with the weight 0.75 solves 389. Dropping forum posts and archived
   pages before the budget is filled lifts embeddings to 425 and the RRF merge to 434
   (`results/l05/budget.json`). The top-five scoreboard (`python -m lessons.l05_hybrid.experiment all`) flatters the
   merge, because keyword search's top five chunks carry about 60% more text.

After trying the exercise, compare your implementation with [the worked solution](answer_key.py).

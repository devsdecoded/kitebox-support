# Exercise 06: the code around a reranker

A reranker is a model that reads the question together with one candidate chunk and returns one relevance score. The
model is somebody else's work. The code around it is yours: which candidates it reads, what happens to the ones it
never reads, what a length limit hides from it, and whether the new order is really better. No model is needed here:
the scores come from a small table in the tests.

1. Open `starter.py` and write `rerank(first, scores, depth)`: re-sort only the top `depth` candidates of the first
   search by score, and leave every chunk below the depth in its place.
2. Write `reranker_can_help(first, holders, depth)`: is a chunk that holds the proof line among the candidates at all?
   If it is not, no reranker can bring the answer up.
3. Write `filter_then_rerank(first, scores, status, depth)`: drop every chunk that is not `current`, then rerank. The
   tests also run the two steps the other way round, so you can see what the order changes.
4. Write `tokens_read(question_tokens, chunk_tokens, limit=512)`: how much of a chunk the model reads before the cut.
5. Write `gained_lost(before, after)`: the questions a change fixed and the questions it broke.
6. Run `pytest exercises/06-rerank` until it passes. The tests check each answer against arithmetic written out in
   their comments. In the toy data the best-scored chunk sits in fifth place, so at a depth of four it never moves.
7. Try it on the real data, with no model needed (it replays saved reranker scores): `python -m lessons.l06_rerank.budget`.
   Every method gets the same prompt budget of help-center text, as in lessons 4 and 5, and a question counts as solved
   when its proof line is fully inside. At 4,000 characters, embeddings alone solve 382 of 651 questions. Reranking
   their top 30 candidates solves 380 with MS MARCO MiniLM-L6-v2 (32 gained, 34 lost; -0.3 points, interval -2.9 to
   +2.2), 407 with bge-reranker-v2-m3 (+3.8 points, interval +1.4 to +6.3) and 411 with Qwen3-Reranker-0.6B
   (+4.5 points, interval +2.2 to +6.8). A perfect reranker over the same 30 candidates would solve 488. Dropping forum
   posts and archived pages before the reranker lifts bge-reranker-v2-m3 to 458 (`results/l06/budget.json`). The
   top-four scoreboard (0.455 for embeddings, 0.498 and 0.548 for the two cross-encoders) flatters them, because their
   top four chunks carry about 24% and 33% more text.

After trying the exercise, compare your implementation with [the worked solution](answer_key.py).

# Exercise 07: the code around a query rewriter

In a chat, the customer's last message is often not a search on its own ("and the Pro version?"). Something has to
decide what text the search is given: the last message, the customer's turns pasted together, or a standalone question
written by a model. The model's writing is somebody else's work. The code around it is yours: what is searched, what
happens when the rewriter fails, what the rewrite added that nobody said, and whether the change really helped. No
model is needed here: the "rewrites" in the tests are plain strings.

1. Open `starter.py` and write `search_text(turns, mode)`: the last message, the customer's turns pasted together, or
   every turn pasted together.
2. Write `new_words(rewrite, turns)`: the words of a rewrite that nobody said in the conversation. A made-up country
   shows up here, and this is the line you want in your log.
3. Write `query_or_fallback(rewrite, turns)`: use the rewrite when there is one, and fall back to the customer's turns
   when the model call failed or returned nothing, so a rewriter outage is never an outage of the search.
4. Write `interleave(first, second)`: merge two ranked lists place by place, without duplicates. This is how the
   rewrite's list and the pasted turns' list are searched together.
5. Write `gained_lost_ids(ids, before, after)`: the conversations a change fixed and the ones it broke, by id, so you
   can read the broken ones.
6. Run `pytest exercises/07-followups` until it passes. The tests check each answer against steps written out in
   their comments.
7. Try it on the real data, with no model needed (it replays saved rewrites): `python -m lessons.l07_followups.budget`.
   Every method gets the same prompt budget of help-center text, as in lessons 4 to 6, and a conversation counts as
   solved when its proof line is fully inside. At 4,000 characters, the last message alone solves 24 of 60 follow-ups.
   The customer's turns pasted together solve 33, with no model. A model's rewrite solves 32 (16 gained, 8 lost against
   the last message; against the pasted turns it is 9 gained and 10 lost). A correct rewrite, written from the
   conversation alone, solves 41, so the gap is the rewriter's mistakes. Searching with the rewrite and the pasted
   turns and merging the two lists solves 38. The same rewriter placed in front of the 591 messages that needed no
   rewriting takes them from 358 solved to 339 (20 gained, 39 lost; -3.2 points, interval -5.8 to -0.7), so over all
   651 messages it scores 371 against 382 for no rewriting at all, and 390 when it runs only on messages that have a
   conversation behind them (`results/l07/budget.json`).

After trying the exercise, compare your implementation with [the worked solution](answer_key.py).

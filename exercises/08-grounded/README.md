# Exercise 08: the checks around a grounded answer

A grounded reply comes in a fixed format: is the question answerable from the excerpts, the answer, and for each claim
the id of an excerpt and a quote copied from it. The model's writing is somebody else's work. The checks around it are
yours: which ids were really shown, whether a quote is really in the excerpt it names, what reaches the customer, and
what a check costs in right answers. No model is needed here: the "replies" in the tests are plain dictionaries.

1. Open `starter.py` and write `clean_id(raw)`: an id without the brackets, quotes, spaces and the full stop or comma a
   model may copy around it. The inside of the id is left alone.
2. Write `known_ids(cited, shown)`: split the ids a reply cites into those that were shown (cleaned, each once, in the
   order cited) and those that never were (as the model wrote them, so you can read them in your log).
3. Write `quote_found(quote, excerpt)`: is the quote really in the excerpt? Capital letters, spacing and markdown marks
   do not count, and a mark is deleted and not replaced by a space. A quote under 12 characters proves nothing.
4. Write `what_to_send(reply, excerpts, gate)`: the model's answer, or the fixed hand-off, under the gate `none`, `id` or
   `quote`. A reply that says it is not answerable, or has an empty answer, is never sent.
5. Write `gate_report(verdicts, sent)`: for a set of replies, how many right answers the gate sent and lost, and how
   many wrong answers it sent and stopped. These two pairs are how a gate is judged.
6. Run `pytest exercises/08-grounded` until it passes. The tests check each answer against steps written out in their
   comments.
7. Try it on the real data, with no model needed (it replays saved replies): `python -m lessons.l08_grounded.budget`.
   There are 645 single messages, 591 with an answer in the help center and 54 without, and every version gets the same
   4,000 characters of excerpts. Free text sends 406 right answers and 52 wrong or invented ones. A reply with ids,
   quotes and a switch for "not answerable" sends 205 right answers and 39 wrong ones after the quote check: the id check
   changes no reply and the quote check stops none, because every one of its 36 wrong answers carries a real id and a
   quote that is really in the excerpt. The loss comes from the format: with the proof in the prompt, the switch held
   back 49 of the 96 questions whose answer is no, where free text held back none. One added sentence in the
   instruction ("an answer of no is still an answer") brings that to 2 of 96, and right answers to 243, and wrong
   answers sent to 66. Change `_plain` in `lessons/l08_grounded/variants.py` back to turning markdown marks into spaces
   and watch the quote check reject 87 of 862 quotes instead of 38 (`results/l08/budget.json`).

After trying the exercise, compare your implementation with [the worked solution](answer_key.py).

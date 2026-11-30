# Exercise 10: check a tool call before the tool runs

A model does not run a tool. It writes a request, a tool name and some arguments, and your code decides what to do with
it. The request can be wrong in a few ways that you can tell apart by looking at the request alone, with no model and no
database: an argument with the wrong name, a missing argument, a value of the wrong type or outside the allowed list, an
order number in the wrong shape, and an order number that nobody gave. In this exercise a request is a plain dict, a
tool's schema is the dict the model sees, and what the customer wrote and what earlier tools returned are lists.

1. Open `starter.py` and write `order_digits(written)`: the six digits of an order number as a person or a model might
   write it (`KB-300113`, `kb300113`, `#KB-300113`, `KB 300113`, `300113`), or `None` for anything that is not six digits
   long. Five digits, seven digits and a letter among the digits (`KB-30O113`) are not repaired by guessing.
2. Write `known_order_digits(customer_texts, listed_ids)`: the numbers a request may use, from what the customer wrote
   and from the order ids a `list_my_orders` call returned.
3. Write `check_order_number(written, known)`: `None` when the number can be used, else the kind and the message the
   model gets back. The message has to say what to do, because the model can only recover from an error it can act on.
4. Write `argument_problems(arguments, schema)`: every problem with the arguments of one call, in a fixed order, each
   with a kind and a message (wrong name, missing, wrong type, value outside the allowed list). A `bool` is not an
   `integer` here, although it is in Python.
5. Write `classify_call(arguments, schema, known)`: the one class of a request, the first that applies.
6. Run `pytest exercises/10-toolcalls` until it passes. The tests check every function against cases written out in
   their comments.
7. Try it on the real data. This part needs the model (Ollama with `qwen3.5:4b`, the 16k-token variant in
   `ollama/Modelfile.kitebox-16k`), and takes about a quarter of an hour for each arm on the laptop the lesson ran on (a
   run takes 3 to 5 seconds): `python -m lessons.l10_tools.run --arms bare,all --trials 3` runs the 56 probes of
   `lessons/l10_tools/probes.py` three times each, on the first-draft tool layer and on the full one, and
   `python -m lessons.l10_tools.budget` prints the table of the lesson. The probes know the right request for each
   customer message, so nothing is judged by a model. In the lesson's run (Ollama 0.40.18, temperature 0.6) the first
   draft was right in 42% of the 168 runs and right on the first try, with no failed request on the way, in 28%; the
   full layer was right in 84% and in 71%. Your numbers will differ a little, because the model is not deterministic,
   so compare the ranges the table prints, not single percentages.

After trying the exercise, compare your implementation with [the worked solution](answer_key.py).

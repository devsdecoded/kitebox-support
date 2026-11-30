# Exercise 04: cut the page without cutting the answer

Open `help_page.md`, the simplified policy for this exercise. A cut every 300 characters lands between “Opened items can”
and “be returned.” A reader could join the two neighbours. The check in this exercise awards a point when one piece
contains the entire reference quote. The fixed split keeps two of the three marked facts whole.

1. Open `starter.py` and write `recursive_split(text, size)`: pieces of at most `size` characters, cut at the biggest
   boundary that works (paragraphs first, then lines, then sentences, then words), with small neighbours packed back
   together while they still fit. The docstring lists the exact rules.
2. Write `evidence_survival(chunks, quotes)`: the share of evidence quotes that sit whole inside one chunk. Use the
   `normalize` function that is already in the file.
3. Run `pytest exercises/04-chunking` until it passes. The last test compares the `fixed_chunks` function (already
   written) with your splitter on `help_page.md`: the fixed cut loses a fact, yours keeps every one.
4. Open the saved `results/l04/survival.json`. On the course corpus, fixed 500-character pieces preserve 247 of 287
   reference-fragment entries. The course's recursive 500 splitter preserves 287. Both strategies still need a search test.
5. From the course repo, run `python -m lessons.l04_chunking.trace ret-04 --budget 2000`. Record the rank and whether the
   mark reaches the prompt for each index. Repeat with `--budget 4000`. For a different failure, try `ret-08 --budget 2000`.
   Examine what fits from the last passage. The trace reads saved embeddings and needs no model service. The per-question
   outcomes are also in `results/l04/budget-hits.json`.

After trying the exercise, compare your implementation with [the worked solution](answer_key.py). The practice splitter
tries sentence boundaries before word boundaries. The corpus experiment used the separator order in
`lessons/l04_chunking/strategies.py`, where the recursive splitter goes from lines to spaces.

# Exercise 02: search by meaning, then check you found the answer

An embedding turns a piece of text into a list of numbers, so texts with similar meaning point the same way. Search is
finding the chunks whose vectors point most like the question's vector. Then you need an honest way to say whether the
search worked.

1. Open `starter.py` and write `cosine_top_k(query_vector, vectors, k)`: the row numbers of the k most similar chunk
   vectors, best first. Use cosine similarity (the dot product divided by both lengths), because real vectors do not all
   have length 1 and a long vector must not win just for being long.
2. Write `hit_at_k(evidence_quotes, ranked_chunks, k)`: true when every evidence quote (the sentence the answer depends
   on) sits whole inside one of the first k chunks. Use the `normalize` function that is already in the file, so capital
   letters, Markdown symbols and extra spaces do not matter.
3. Run `pytest exercises/02-retrieval` until it passes. The tests use tiny hand-made vectors; they need no model.
4. Try it on the real data (needs Ollama running with `qwen3-embedding:0.6b`; not part of the tests):
   `python -m lessons.l02_first_rag.experiment retrieval`. On our machine, with fixed 1000-character chunks, the answer
   was in the top 5 chunks for 47% of the questions (hit@5 0.47, hit@1 0.18, hit@10 0.58; `results/l02/retrieval.json`).
   Compare yours with the numbers the run prints.

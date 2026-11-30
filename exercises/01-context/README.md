# Exercise 01: catch the silent cut

Ollama answers with HTTP 200 even when it dropped most of your prompt. Make that impossible to miss.

1. Open `starter.py` and write `check_before_send(prompt_tokens, max_tokens, num_ctx)`: refuse a prompt that cannot fit
   with its answer budget. Then write `assert_fits(sent_tokens, read_tokens)`: raise `ContextOverflow` when the model read
   fewer tokens than you sent.
2. Run `pytest exercises/01-context` until it passes.
3. Run `python -m lessons.l01_paste_everything.probe` and compare your machine's numbers with ours in
   `results/l01-pilot/probe.json` (prefill speed, generation speed, how much of the model stays on the GPU).

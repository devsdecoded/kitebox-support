# Exercise 11 · The agent loop

Write `run_agent` in **starter.py**. It needs no model, database, GPU or API key: the tests play the model with scripted replies.

Your loop has to do five things.

1. Ask the model. A reply with no tool calls ends the loop with the reason `answered`.
2. Keep the history whole: append the model's request, then exactly one result for every call, under the same id.
3. Turn a crashing tool into a result with an `error` field, so the model still gets an answer to its call.
4. Stop after `max_turns` model calls with `turn_limit`.
5. Stop with `no_progress` when the same call has returned the same result three times. The same call with a new result is progress.

From the course repo:

```text
python -m pytest exercises/11-agent-loop -q
```

The tests fail at the start. To run them against the worked solution, set the environment variable `KITEBOX_EXERCISE_11` to `solution`.

The lesson's own version, with a time budget and typed results, is `lessons/l11_agent_loop/agent.py`. Run it against a local model with:

```text
python -m lessons.l11_agent_loop.runs main --seeds 5
```

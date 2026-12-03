# Lesson 11 · The agent loop

An agent loop asks the model, runs the tools it asks for, appends one result per call and asks again, until the model
replies or a guard stops it. This folder builds that loop in plain Python, with no framework, around one customer
question.

| File | What it is |
|---|---|
| [`minimal.py`](minimal.py) | The smallest loop, as the lesson first shows it |
| [`agent.py`](agent.py) | The loop with a turn limit, a time budget, a repeated-call check and a result for a crashing tool |
| [`runs.py`](runs.py) | Runs one question on a local model and saves every message |
| [`with_sdk.py`](with_sdk.py) | The same loop run by the OpenAI Agents SDK |

## Without a model

The tests play the model with scripted replies:

```text
uv run pytest tests/test_l11_loop.py -q
```

Then write the loop yourself in [the exercise](../../exercises/11-agent-loop/README.md).

## With a local model

The saved runs use Qwen3.5 4B with a 16k context window. Create it once, then set the environment variable
`KITEBOX_CHAT_MODEL=kitebox-qwen3.5-4b-16k`:

```text
ollama create kitebox-qwen3.5-4b-16k -f ollama/Modelfile.kitebox-16k
uv run python -m lessons.l11_agent_loop.runs main --seeds 5
```

The Agents SDK version needs the `agents` group:

```text
uv sync --extra dev --extra agents
uv run python -m lessons.l11_agent_loop.with_sdk
```

## Saved runs

[`results/l11/loop`](../../results/l11/loop) holds 20 runs of each case below (seeds 1 to 20, temperature 0.6), one run
per line with every message. Running a case again overwrites its file.

| Case | What changes |
|---|---|
| `main` | The return question about a tablet, with the app as it is |
| `bare` | Every tool error is replaced by the words "Request failed." |
| `down` | A tracking question while the tracking tool is unavailable and says "Try again." |
| `honest` | `down`, with a delivery check whose result says that nothing was opened |
| `look` | The tablet question, with the instruction to look things up before asking the customer |
| `charger` | A question about a charger, where two orders could match, with the original instruction |
| `control` | The charger question with the `look` instruction |
| `match` | The tablet question, with the instruction to ask only when more than one item matches |
| `match-control` | The charger question with the `match` instruction |
| `told` | The charger question with `look`, and a result that names the customer's other items of the same kind |

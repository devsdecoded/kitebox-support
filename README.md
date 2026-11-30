# Kitebox support: build a production AI support agent on your laptop

A free course. You build one app, a customer-support assistant for **Kitebox**, a fictional online electronics
store, from a single model call to a deployed agent with tools, human-approved refunds and an eval gate.

Every lesson follows the same loop: build the simple version, **watch it fail on a real, measured case**, add the
technique that exists for exactly that failure, and prove with the eval set that it fixed it. If a popular
technique does not help on this data, the lesson says so.

Everything runs locally on free models with [Ollama](https://ollama.com). No API keys. The code speaks the
OpenAI-compatible API, so moving to a hosted model later is a two-line change in `kitebox/config.py`.

## What you need

- Windows, macOS or Linux, Python 3.12 or 3.13, about 8 GB of free disk space.
- A GPU with 6 GB of memory makes answers fast. Without one, everything still runs on the CPU, more slowly.
- The course was measured on a laptop with an NVIDIA RTX 4050 (6 GB) and 16 GB of RAM.

## Setup

```bash
# 1. Install Ollama from https://ollama.com/download, then pull the two models (about 4 GB in total)
ollama pull qwen3.5:4b
ollama pull qwen3-embedding:0.6b

# 2. Install uv (https://docs.astral.sh/uv/), then the project
uv sync --extra dev

# 3. Check that everything works
uv run python -m scripts.validate_golden
```

## What is in the repo

| Path | What it is |
|---|---|
| `data/help_center/` | The store's help center: policies, terms, product guides (Markdown with front matter) |
| `data/products/` | One page per product, generated from `data/catalog/products.json` |
| `evals/golden.yaml` | The golden question set: every question has a reference answer and the exact evidence sentence |
| `evals/conversations.yaml` | Follow-up questions that only make sense with the chat history |
| `kitebox/` | The app. It grows lesson by lesson |
| `lessons/lNN_*/` | The experiment behind each lesson: run it and you get the numbers shown in the video |
| `results/` | Our measured results, to compare with yours |

Each lesson has two git tags: `lesson-NN-start` (the app before the lesson) and `lesson-NN-end` (after it), so you
can join at any lesson.

## Lessons

| # | Lesson | The failure it starts from |
|---|---|---|
| 1 | Paste the help center into the prompt | The model silently reads only a fraction of it |
| 2 | RAG from scratch in pure Python | Confident answers to questions the help center never covers |
| 3 | Evals instead of vibes | A prompt that "looks better" and breaks other answers |
| 4 | Chunking, measured | The answer is cut in half between two chunks |
| 5 | Hybrid search | Embeddings miss model numbers and error codes |
| 6 | Rerankers | The right passage is ranked 8th and only the top 4 are sent |
| 7 | Follow-up questions | "And for the Pro?" retrieves the wrong thing |
| 8 | Grounded answers | Citations to passages the model never saw; stale policy wins |
| 9 | pgvector | Region filters return too few rows; deleted pages keep answering |
| 10 | Tool calling | Invented order numbers |
| 11 | [The agent loop](lessons/l11_agent_loop/README.md) | Bound tool dispatches, require an applicable policy decision, and [run the no-model exercise](exercises/11-agent-loop/README.md) |
| 12 | Prompt injection and data leaks | Another customer's order through a tool |
| 13 | Human in the loop | An approved refund lost when the server restarts |
| 14 | Serving | One GPU, many customers, and buffered streams |
| 15 | Production | A model update breaks answers that worked yesterday |

## Licence

Code: MIT. The Kitebox store, its help center and its data are fictional and written for this course.

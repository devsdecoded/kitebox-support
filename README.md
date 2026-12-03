<p align="center">
  <img src="https://raw.githubusercontent.com/devsdecoded/.github/main/profile/banner.png" alt="DevDecoded" width="100%">
</p>

<h1 align="center">Kitebox support</h1>

<p align="center">
  <b>Build a production AI support agent on your laptop.</b><br>
  Free local models. No API keys. Every technique is added only after you watch the simple version fail.
</p>

<p align="center">
  <a href="https://github.com/devsdecoded/kitebox-support/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/devsdecoded/kitebox-support/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12 and 3.13" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-00C8FF?labelColor=0B1016">
  <img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-00C8FF?labelColor=0B1016">
  <a href="https://www.youtube.com/@devdecodedtech"><img alt="YouTube" src="https://img.shields.io/badge/YouTube-@devdecodedtech-00C8FF?logo=youtube&logoColor=white&labelColor=0B1016"></a>
</p>

---

## What you build

One app, a customer-support assistant for **Kitebox**, a fictional online electronics store. It starts as a single model call and ends as a deployed agent with tools, human-approved refunds and an eval gate.

Every lesson follows the same loop:

```mermaid
flowchart LR
    A["Build the<br/>simple version"] --> B["Watch it fail on a<br/>real, measured case"]
    B --> C["Add the technique<br/>made for that failure"]
    C --> D["Prove the fix<br/>with the eval set"]
    D -. "next failure" .-> B
```

If a popular technique does not help on this data, the lesson says so.

Everything runs locally on free models with [Ollama](https://ollama.com). The code speaks the OpenAI-compatible API, so moving to a hosted model later is a two-line change in `kitebox/config.py`.

## What you need

- Windows, macOS or Linux, Python 3.12 or 3.13, about 8 GB of free disk space.
- A GPU with 6 GB of memory makes answers fast. Without one, everything still runs on the CPU, more slowly.
- The course was measured on a laptop with an NVIDIA RTX 4050 (6 GB) and 16 GB of RAM.

## Quick start

```bash
# 1. Install Ollama from https://ollama.com/download, then pull the two models (about 4 GB in total)
ollama pull qwen3.5:4b
ollama pull qwen3-embedding:0.6b

# 2. Install uv (https://docs.astral.sh/uv/), then the project
uv sync --extra dev

# 3. Check that everything works
uv run python -m scripts.validate_golden
```

Later lessons need extra packages. Install only the group for the lesson you are on:

| Lessons | Command |
|---|---|
| 1 to 4 | `uv sync --extra dev` |
| 5 and 6 (search, rerankers) | `uv sync --extra dev --extra retrieval` |
| 9 (pgvector) | `uv sync --extra dev --extra pgvector` |
| 11 and 13 (agents) | `uv sync --extra dev --extra agents` |
| Serving | `uv sync --extra dev --extra serving` |
| Everything | `uv sync --all-extras` |

## Lessons

Each lesson starts from a failure you can reproduce. The code for lessons 1 to 11 and 13 is in this repo now. The rest are on the way.

| # | Lesson | The failure it starts from | Code |
|---|---|---|---|
| 1 | Paste the help center into the prompt | The model silently reads only a fraction of it | [`l01_paste_everything`](lessons/l01_paste_everything) |
| 2 | RAG from scratch in pure Python | Confident answers to questions the help center never covers | [`l02_first_rag`](lessons/l02_first_rag) |
| 3 | Evals instead of vibes | A prompt that "looks better" and breaks other answers | [`l03_evals`](lessons/l03_evals) |
| 4 | Chunking, measured | The answer is cut in half between two chunks | [`l04_chunking`](lessons/l04_chunking) |
| 5 | Hybrid search | Embeddings miss model numbers and error codes | [`l05_hybrid`](lessons/l05_hybrid) |
| 6 | Rerankers | The right passage is ranked 8th and only the top 4 are sent | [`l06_rerank`](lessons/l06_rerank) |
| 7 | Follow-up questions | "And for the Pro?" retrieves the wrong thing | [`l07_followups`](lessons/l07_followups) |
| 8 | Grounded answers | Citations to passages the model never saw; stale policy wins | [`l08_grounded`](lessons/l08_grounded) |
| 9 | pgvector | Region filters return too few rows; deleted pages keep answering | [`l09_pgvector`](lessons/l09_pgvector) |
| 10 | Tool calling | Invented order numbers | [`l10_tools`](lessons/l10_tools) |
| 11 | The agent loop | One tool call is not enough, and a reply can claim work that was never done | [`l11_agent_loop`](lessons/l11_agent_loop) · [exercise](exercises/11-agent-loop/README.md) |
| 12 | Prompt injection and data leaks | Another customer's order through a tool | coming |
| 13 | Human in the loop | An approved refund lost when the server restarts | [`l13_human_approval`](lessons/l13_human_approval) |
| 14 | Serving | One GPU, many customers, and buffered streams | coming |
| 15 | Production | A model update breaks answers that worked yesterday | coming |

Each lesson also has a hands-on exercise in [`exercises/`](exercises), with tests you can run.

## What is in the repo

| Path | What it is |
|---|---|
| `data/help_center/` | The store's help center: policies, terms, product guides (Markdown with front matter) |
| `data/products/` | One page per product, generated from `data/catalog/products.json` |
| `evals/golden.yaml` | The golden question set: every question has a reference answer and the exact evidence sentence |
| `evals/conversations.yaml` | Follow-up questions that only make sense with the chat history |
| `kitebox/` | The app. It grows lesson by lesson |
| `lessons/lNN_*/` | The experiment behind each lesson: run it and you get the numbers shown in the video |
| `exercises/` | One exercise per lesson, with tests |
| `results/` | Our measured results, to compare with yours |

Git tags `lesson-NN-start` and `lesson-NN-end` will mark the app before and after each lesson as it is released, so you can join at any lesson.

## Questions and bugs

Open an [issue](https://github.com/devsdecoded/kitebox-support/issues/new/choose) with the lesson, the exact command you ran and the output.

## Licence

Code: MIT. The Kitebox store, its help center and its data are fictional and written for this course.

# Lesson 11 lab · The agent loop

The runnable lab covers three separate questions. How many model calls and tool dispatches occur? What evidence must code have before it releases a policy decision? When is deciding the next search from its result useful?

## Reproduce the no-model examples

From the course repo root, after installing the project's Python dependencies:

```powershell
python -m lessons.l11_agent_loop.probe
python -m pytest tests/test_l11_agent_loop.py tests/test_agent_loop.py tests/test_agent_tools.py tests/test_agent_tasks.py -q -p no:cacheprovider
```

The probe opens the baseline Kitebox SQLite fixture read-only. It runs the existing `AgentSession` against the same two scripted responses in two conditions. Each response asks for three synthetic reads. The model-round limit is two in both. In the first condition all six mock handlers run. In the second, a separate dispatch limit of five refuses the sixth read while preserving its error receipt. The model-round limit, dispatch budget and completion outcome are separate concepts.

A separate run uses application-led tool selection against signed-in fictional customer `C-1001` and the Kite Tab 11 in order `KB-300113`. The order was placed November 4 and delivered November 9. The course clock is November 20, 2026. A scripted candidate applies a thirty-day rule and says December 9. The matching policy outcome for an opened tablet and change of mind uses fifteen days from delivery, so the deadline is November 24. The eligibility outcome is true at this course date. No receipt blocks the decision. A receipt without the decisive opened value yields a clarification. The guard requires the same order, line, opened value and reason, and ignores failed tool calls. The call output is a code-owned decision; dates and numbers here are properties of the fictional store, without any real-world legal or merchant policy claim.

The bounded retrieval loop starts from the user query, copies result snippets into evidence keyed by chunk ID, then lets the selector choose another search. Code deduplicates queries, bounds planner rounds and actual retrieval calls, and stops on no progress or elapsed duration. Its deadline is cooperative admission plus rejection of late output. It cannot force a running backend to cancel. The final citation validator checks source excerpts. It cannot prove the prose is entailed.

## Walk through the failures

```powershell
python -m lessons.l11_agent_loop.practitioner
python -m pytest exercises/11-agent-loop -q
$env:KITEBOX_EXERCISE_11 = 'solution'
python -m pytest exercises/11-agent-loop -q
Remove-Item Env:KITEBOX_EXERCISE_11
```

The [practitioner replay](../../results/l11/practitioner-replay.json) captures the next conversational messages, including a refusal with its original call ID. It deliberately removes that result from a copy to reproduce a missing message. The validation batch records unknown tool, malformed JSON, missing field, ownership refusal and a successful read. The policy cases include a wrong draft, an inapplicable decision, a clarification and a matching decision. The search replays show a duplicate query, a different query that returns the same passage, a useful follow-up and a late result from an injected clock. The starter exercise is expected to fail until you implement both checks. The worked solution runs those same tests.

## Reproduce the paired search comparison

```powershell
python -u -m lessons.l11_agent_loop.benchmark --per-group 4 --trials 2
```

The runner checks local Ollama 0.40.18, the locally installed `kitebox-qwen3.5-4b-16k:latest` tag and the Qwen embedding digest against the recorded manifest. It forces loopback and ignores proxy environment variables. It uses the existing L4 saved document vectors for the frozen course corpus and never writes the L4 cache. The exact Qwen model, runtime, dataset, limits and code hashes are recorded with the run. If rerunning after an intentional runtime/model change, pin the new inputs and use a distinct output directory. Historical measurements belong to the original manifest.

Each seed runs all three arms on the same twelve cases. Cases are deterministically sampled from the existing customer-phrased reference set, with four single, four compound and four unanswerable. Answerable candidates must have all annotations representable in current, in-scope help-center chunks. The scope restriction keeps out mixed-region ambiguous tasks and catalog-dependent evidence. Cases are a course panel with pre-existing annotation, without an independent previously unseen production holdout. The two matched seeds are 42 and 43. Requests are rotated by case and seed to reduce fixed-order effects.

| Arm | Retrieval decisions |
|---|---|
| Fixed | The application sends the question as one search. |
| Batch | The model proposes up to two additional searches before seeing any retrieved excerpts. The application executes the initial question and distinct proposed searches. |
| Adaptive | The application starts with the same question. The model sees its retrieved excerpts before proposing one additional search at a time. |

All three arms rank the same L4 Markdown chunks with dense retrieval and BM25 fused by reciprocal rank fusion, filtered to current help-center pages for the case region. They use five snippets per search, the same maximum of three searches, two planner model calls and shared elapsed search budget, plus the same final reader. The reader model performs a separate call and uses the existing L8 citation/quote check. The production-shaped dense-only `HelpCenterIndex` one-query reference is reported separately and runs without the reader. It uses different chunking and index scoring, so the difference from hybrid fixed cannot be attributed to planning.

- **Complete annotated evidence** counts answerable prompts where the accumulated excerpts contain every labeled fragment. Unanswerable prompts have no evidence target, so use the answerable denominator for this metric.
- **Cited chunks cover the annotations** counts answerable prompts whose checked cited chunks contain all fragments. This describes the *chunks*, separate from whether the quote or customer prose covers every claim.
- **Scoped outcome** counts either that citation coverage on answerable prompts or checked abstention on unanswerable prompts. This does not assert semantic correctness, completeness of the prose, retrieval recall beyond the supplied labels, or production task reliability.
- **Actual work** records search calls, total model calls including the final reader, prompt tokens and wall time. Prompt counts come from the runtime. The first measured model call includes cold load and can skew means. Tool results themselves are inspectable via the recorded chunk IDs and fixed course artifacts.
- **Repeat reliability** here is the number of these twelve tasks passing the scoped outcome under both saved seeds. The score is a small-panel observation. Do not extrapolate it to every customer, every model or all trial distributions.

## Recorded result

The evidence contains 72 scored runs, 24 per arm. The local model calls themselves are counted separately below.

| Result | Fixed | Batch | Adaptive |
|---|---:|---:|---:|
| All annotated fragments found, answerable runs | 10/16 | 15/16 | 13/16 |
| All annotated fragments found, compound slice | 4/8 | 7/8 | 7/8 |
| All annotated fragments found, single slice | 6/8 | 8/8 | 6/8 |
| Checked cited chunks covered all annotations | 7/16 | 7/16 | 7/16 |
| Checked abstentions on unanswerable runs | 8/8 | 8/8 | 8/8 |
| Scoped outcomes passed, all runs | 15/24 | 15/24 | 15/24 |
| Scoped outcome passed under both seeds | 7/12 tasks | 7/12 tasks | 7/12 tasks |
| Mean searches per run | 1.00 | 3.00 | 2.58 |
| Mean model calls per run, including the reader | 1.00 | 2.00 | 2.88 |
| Mean prompt tokens summed across calls | 878 | 1,607 | 2,983 |

The three outcomes agreed on every matched question and seed. Compared with fixed, batch added complete evidence in five of the twenty-four pairs and adaptive in three. Both tied fixed on the rest. The existing dense one-query reference found all annotated evidence for three of the eight answerable questions. Its retriever differs, and it excludes the reader and repeat trials.

### Inspect two runs

- **Split payment, sit-p035.** Fixed retrieved the passage describing both refund destinations. It missed the annotated timing-table fragment. Batch found both chunks under both seeds. Adaptive found both under seed 42 and explicitly selected no follow-up under seed 43. None of those runs cited both annotated chunks. The literal destination answer is a separate question.
- **Holiday Plus return, sit-p011.** The adaptive arm retrieved all three annotated passages in both runs. It cited the holiday article's February 8 example for a December 10 delivery and answered February 8 for this question's December 12 delivery. The Plus window is 60 days. December 12 plus 60 calendar days is February 10, later than January 31. The scope of the stored citation check is quote presence, and it accepted a quote actually found in the cited passage. Apply the rule to the case facts in code. [Holiday policy](../../data/help_center/holiday-returns-2026.md) · [Plus policy](../../data/help_center/kitebox-plus.md) · [Policy window](../../kitebox/policy.py)

The files [probe](../../results/l11/probe.json), [manifest](../../results/l11/benchmark/manifest.json), [raw trials](../../results/l11/benchmark/trials.jsonl), [summary](../../results/l11/benchmark/summary.json), [dense reference](../../results/l11/benchmark/dense_reference.json) and [environment](../../results/l11/environment.json) are the evidence record. The experiment changes the search decision policy. It runs no write tools or external requests.

The [matched rerun](../../results/l11/practitioner-benchmark/manifest.json) repeated the same question and seed pairs, with 24 completed trials per route. The [cost summary](../../results/l11/practitioner-cost.json) aggregates the [raw calls](../../results/l11/practitioner-benchmark/trials.jsonl) as mean model calls, mean prompt and generated tokens, and median elapsed time through the final reply check. The replay's injected clock is separate from those measured wall times.


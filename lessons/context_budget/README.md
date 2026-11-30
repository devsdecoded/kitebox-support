# Context budget · deterministic working-context lab

The lab compares which parts of a support ticket reach the next model call under a fixed request size. Run it without a model from the Kitebox course repository root.

```powershell
python -m lessons.context_budget.run
python -m pytest lessons/context_budget/test_replay.py -q -p no:cacheprovider
ruff check lessons/context_budget
```

The [saved replay](../../results/context-budget/replay.json) contains the exact serialized message lists, one row per case and strategy, plus source hashes, budgets, stop evidence and aggregate counts. It is generated without timestamps or inference. The byte unit is the UTF-8 serialization of the JSON messages envelope. It includes role and message framing in that envelope, while provider tokenization, chat templates and tool-schema overhead are outside this lab. The 2,200-byte cap is a teaching fixture, not a context-window specification.

## Cases and comparisons

Four ordinary-shaped synthetic support cases use exact existing Kitebox policy excerpts, with fictional case and actor identifiers. Ordinary here describes the shape of these deliberately small tickets and is not a claim about production frequency. The separate stress slice adds six ancillary tool exchanges to a tablet return with a customer correction, and to a holiday return with an archived and current policy result.

| Strategy | What the application sends |
|---|---|
| Full replay | All complete earlier blocks with the current question. The evaluator marks an oversized prompt unready rather than assuming provider behavior. |
| Recent only | The newest contiguous suffix of whole exchanges that fits, plus the current question. It can discard an older prerequisite. |
| Compact tool projections | Use the same recency rule after dropping ancillary tool details, keeping normalized scalar fields and the leading excerpt of each tool result. |
| Blind summary | A fixed extraction proxy retains each block's headline, first two fields and first sentence of one quoted excerpt, then uses recency. This executable lossy baseline supplies no measurement about LLM summarization quality. |
| Pinned state and scoped evidence | The app assembles latest typed facts and follows one evidence reference selected by the support route. The scoped read validates case, actor and policy revision, then returns the exact original excerpt. This arm uses a task-aware route and one read attempt per case. |

The text of the final user question is the same across strategies. Source admission is common and precedes the comparison. Only authoritative synthetic event fields become typed state. Pinned state keys update chronologically after a recorded correction. The policy reference here is provided by the route because it already knows which rule applies. The fixture does not evaluate choosing that rule from an arbitrary question or extracting trustworthy fields from raw chat.

The reader scores actual serialized content. A row is ready if it is inside the budget, preserves all required current case values and includes the exact revision-scoped quote without an unmatched tool result. A row exposing superseded history can still be ready if it also carries the necessary facts. Stale and conflicting facts are counted separately. Readiness is an availability invariant, not an answer-quality score. It permits a model to use the source, without proving that it will do so.

## Recorded results

| Strategy | Ordinary ready | Mean ordinary UTF-8 bytes | Stress ready | Mean stress UTF-8 bytes |
|---|---:|---:|---:|---:|
| Full replay | 4/4 | 1,329.50 | 0/2 | 6,017.50 |
| Recent only | 4/4 | 1,329.50 | 0/2 | 1,903.50 |
| Compact tool projections | 4/4 | 1,147.50 | 0/2 | 1,980.00 |
| Blind summary | 2/4 | 707.00 | 0/2 | 1,408.00 |
| Pinned state and scoped evidence | 4/4 | 749.25 | 2/2 | 876.00 |

The recent and compact stress prompts fit but lost older facts. The two full prompts included the facts and exceeded the budget. The pinned variant retained the needed case fields and quote in both stress cases, with an extra scoped evidence read each time. On the ordinary rows, compact projections retained the same required inputs as pinned state and used zero extra reads. Compare the added implementation and read cost before adopting it.

The scope probe denies the same reference under an unrelated case, actor or policy revision. The message-cut probe starts its retained suffix on a tool result and exposes the missing call. The recent and compact mechanisms instead keep whole tool exchanges. None of these examples measure provider-specific malformed-message behavior, model accuracy, latency, memory, response quality or prevalence of long conversations.


## Small local 4B check

The separate [local run](../../results/context-budget/live-check.json) used three ordinary-shaped cases and one call per projection. Ollama 0.40.18 served the course's 16K Qwen3.5:4B tag at the pinned digest. Requests used the recorded zero-temperature, seed 42 configuration. The three cases were the return clock, battery warranty threshold, and a Flash Deal price adjustment. Each case supplied the same four candidate answer options in the same order to full replay, compact projection and pinned state. The direct rubric checks the exact factual choice and the exact reference ID separately. Each serialized projection is quoted inside the same two-message input, so this does not exercise tool-message parsing on the live endpoint.

| Projection | Factual matches | Matching reference IDs | Mean reported prompt tokens |
|---|---:|---:|---:|
| Full | 2/3 | 3/3 | 446.33 |
| Compact | 2/3 | 3/3 | 414.33 |
| Pinned | 2/3 | 3/3 | 313.33 |

For the Flash Deal case, all three responses returned Unknown while citing the applicable reference. The supplied excerpt was the bullet `- **Flash Deals**, which are limited-time prices shown with a countdown timer` on its own. The preceding sentence that governs this bullet was missing. The cited bullet exists at that revision and the content-availability check was satisfied, but the bullet alone cannot show whether Flash Deals are excluded. Unknown was a reasonable answer to the supplied information. The factual-match count used the store's known policy answer as the target.

The [anchored rerun](../../results/context-budget/live-check-anchored.json) changed only the supplied excerpt. It restored the exact preceding sentence and intervening blank line from the same [Kitebox price adjustment document](../../data/help_center/price-adjustment-and-match.md).

```text
Price adjustments are not available for:

- **Flash Deals**, which are limited-time prices shown with a countdown timer
```

All three changed their factual choice to “The offer is excluded from price adjustment” and kept the same reference ID. The change added 46 UTF-8 bytes to each serialized replay envelope and 10 runtime-reported prompt tokens to each checked request.

| Projection | Replay envelope bytes, bullet → anchored | Prompt tokens, bullet → anchored |
|---|---:|---:|
| Full | 1,285 → 1,331 | 426 → 436 |
| Compact | 1,103 → 1,149 | 394 → 404 |
| Pinned | 699 → 745 | 294 → 304 |

This single case separates source identity, exact text presence and sufficient policy context. It demonstrates one observed context intervention. The three-case panel supplies no general accuracy, latency or stress result. The timing fields include uncontrolled model loading and caching effects and should not be compared as latency measurements.

```powershell
python -u -m lessons.context_budget.live_check
python -u -m lessons.context_budget.live_check --anchor-flash
```

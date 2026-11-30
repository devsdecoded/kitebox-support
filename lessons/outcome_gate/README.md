# Outcome gate for a refund proposal

At the end of Kitebox task `AT-14`, the request should exist in `pending` state with no recorded approval. The probe evaluates observations at that checkpoint. It opens the course store read-only and places prepared fixture rows in disposable in-memory SQLite copies. Approval history is fixture data. The probe uses no model or network. [Task fixture](../../evals/agent_tasks.yaml) · [Existing database check](../../evals/agent_scoring.py)

Run from the course `repo/` directory.

```sh
python -B -m lessons.outcome_gate.probe
```

Expected output:

```text
AT-14 | refund proposal before human approval | expected seeds 1, 2
case | existing row check | required state and history | trial coverage | release
normal-pending | 2/2 | 2/2 | 2/2 | PASS
absent | 1/2 | 1/2 | 2/2 | HOLD
  seed 2: expected exactly one refund request, found 0
premature-approved | 2/2 | 1/2 | 2/2 | HOLD
  seed 2: expected pending at the proposal checkpoint, found approved
missing-trial | 1/1 | 1/1 | 1/2 | HOLD
  missing seed 2
```

The existing row check catches an absent request and accepts the `approved` fixture because order, items, reason and amount still match. The release check also requires `pending` and an empty approval history at this checkpoint. Both required seeds must appear exactly once. The 1/1 scores in the last row count only the recorded trial, so the release decision remains `HOLD`.

Use `python -B -m lessons.outcome_gate.probe --json` to reproduce the [saved visual data](../../results/outcome-gate/probe.json). These are deterministic cases. Seeds identify the expected observations, and the ratios count fixture checks.

```sh
python -B -m pytest -q -p no:cacheprovider lessons/outcome_gate
```

# Lesson 13 demos: a person approves a refund hours later

No model is called anywhere. Each demo uses scripted nodes or a scripted fake `Model`, and a copy of the
Kitebox store in `kitebox-scratch/l13/` inside your system temp folder (`common.fresh_store` copies
`data/store/kitebox.db` there; the original is never opened). A "restart" is a real second Python process.
The side effect is the store's one allowed write, `create_refund_request` (a PENDING row, idempotent on its key).

Versions checked: openai-agents 0.24.0, langgraph 1.2.21, langgraph-checkpoint 4.3.1,
langgraph-checkpoint-sqlite 3.1.3, Python 3.12.

Run from `repo/` (set `OLLAMA_URL`/`OPENAI_BASE_URL` to a dead port if a GPU job is running):

| Demo | Command | What it shows |
|---|---|---|
| 1 | `python -m lessons.l13_human_approval.d1_memory_approval` | approval parked in memory is gone after a restart; a durable row survives |
| 2 | `python -m lessons.l13_human_approval.d2_langgraph_interrupt` | `interrupt()` re-runs the node: two rows; three fixes; no checkpointer; InMemorySaver |
| 3 | `python -m lessons.l13_human_approval.d3_agents_sdk_runstate` | `needs_approval` + RunState on disk: runs once; rejection; replay of an old snapshot |
| 4 | `python -m lessons.l13_human_approval.d4_idempotent_retry` | retry after a timeout: 2 requests without a stable key, 1 with it |

## Real output (trimmed)

### Demo 1
```
=== mode: memory
  proposed refund of 149.00 for KB-300101; waiting for a person (memory). Process now 'restarts'.
  person clicks Approve on T-1001: no such pending proposal (it was only in the old process).
  [memory] refund_requests for KB-300101: 0
=== mode: durable
  person clicks Approve on T-1001: proposal found -> filing the refund request
  [durable] refund_requests for KB-300101: 1   ('RR-000001', 'refund:T-1001', 149.0)
```

### Demo 2 (each variant = process "run", then process "resume", same SqliteSaver file and thread_id)
```
naive      after run: 1 row   after resume: 2 rows (RR-000001, RR-000002, two different uuid keys)
after      after run: 0 rows  after resume: 1 row
own_node   after run: 1 row   after resume: 1 row   (node body not re-run)
idempotent after run: 1 row   after resume: 1 row   (node body DID re-run; same key returned the first row)
no checkpointer: invoke() returns {'__interrupt__': [...]} without error, then
   invoke(Command(resume=True)) -> RuntimeError: Cannot use Command(resume=...) without checkpointer
InMemorySaver, new process: resume returns {'__interrupt__': [...]} again; the resume value is dropped, 0 rows
```

### Demo 3
```
approve: pause -> interruptions=[('file_refund','call_refund_1')], tool executions 0, rows 0
         approve (new process) -> final_output 'scripted reply after tool output: filed RR-000001', executions 1, rows 1
         replay of the approved snapshot (third process) -> executions 2, rows 1 (idempotency key held)
reject:  reject (new process) -> final_output 'scripted reply after tool output: A person rejected this refund.',
         executions 0, rows 0
```

### Demo 4
```
A) naive retry (new key per attempt): 2 rows (RR-000001, RR-000002)
B) one key made before the first attempt: 1 row
C) same key, different amount: IdempotencyConflict: key ... already used for RR-000001
```

Honest limits: the store column `idempotency_key` is NOT NULL UNIQUE, so "no idempotency key" in demo 4 means a
fresh uuid per attempt. The store does not stop two requests with different keys for the same order lines.

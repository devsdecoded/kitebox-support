# Exercise 11 · Stop on the right boundary

Fill in the two functions in **starter.py**. The fixture uses an already authorized order and an in-memory decision. It needs no model, database, GPU or API key.

1. Before a model call, enforce the model-round limit and deadline. Before **each** tool call, enforce the tool-dispatch limit and deadline. Work already proposed in the last model call can run if its own limits permit it. Count it just before actual dispatch.
2. Before an eligibility reply, require a typed policy decision matching the order, item, effective policy version and confirmed opened status. A negative decision from the correct scope is still a valid decision. An unknown condition requires clarification.

From the course repo, run:

```text
python -m pytest exercises/11-agent-loop -q
```

The tests fail initially. Write your solution in **starter.py**. The worked solution can be checked separately by setting the environment variable **KITEBOX_EXERCISE_11** to **solution** and rerunning the same command.

The full Kitebox exercise uses the application-owned user identity as well. A matching receipt lets the app publish its exact eligibility status and deadline. The receipt does not grant authorization for writes. The deadline check in this exercise controls admission only. An actual tool timeout or uncertain result has to be handled at its call boundary.

Run the saved store probe from the repo root:

```text
python -m lessons.l11_agent_loop.probe
```

The probe reproduces the two-model-call and six-dispatch case and the November tablet example without calling a model or modifying the store.


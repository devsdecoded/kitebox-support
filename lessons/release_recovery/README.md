# Recover a support release without losing a committed request

Run from the course demo repo.

```text
python -B -m lessons.release_recovery.drill
python -B -m pytest -q lessons/release_recovery
```

[Saved replay](../../results/release-recovery/drill.json) and [drill source](drill.py).

| Check | Evidence |
|---|---|
| The index is one artifact of the release. | **Replayed.** In the fixture, a candidate index contains a different policy revision. Changing the app identifier alone leaves the same index and the day-20 smoke ticket would produce the wrong outcome. The compatibility check holds the release in both cases. |
| A known release is only usable on a compatible live schema. | **Replayed.** The known fixture manifest restores the expected smoke outcome on schema 1. The same manifest holds on simulated schema 2. |
| Recovery preserves already committed effects. | **Replayed.** The drill commits one pending request into a file-backed SQLite ledger and closes the connection. The retry on a new connection gets the stored receipt for the same operation and the count stays one. |
| Versioned desired state and database transactions are independent tools. | **Primary documentation.** OpenGitOps describes immutable versions of desired state. SQLite documents commit and transaction semantics. [OpenGitOps](https://opengitops.dev/) · [SQLite](https://sqlite.org/lang_transaction.html) |

The app revision and support-policy windows are synthetic. The drill simulates an app restart with a reopened database and a lost reply with an unacknowledged commit. It measures neither real deployment recovery time nor durability under machine failure. A packaged service exercise would also pin model, prompt, tool, corpus and evaluator identities and check their resolved values from the running service.

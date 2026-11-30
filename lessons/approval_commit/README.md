# File one approved support request

A fictional support operator approves a pending refund request. Two workers resume the same operation. Try the lab to see what the database saved when a worker exits before replying.

From the course repo, run the stdlib-only exercise with Python 3.12 or 3.13.

```powershell
python -B -m lessons.approval_commit.lab
python -B -m pytest -q lessons/approval_commit
```

The [lab source](lab.py) creates disposable SQLite files and starts separate worker processes. The [saved trace](../../results/approval-commit/lab.json) includes exact database rows, receipts, worker exit codes, and Python and SQLite versions.

## Read the transaction

1. Start a write transaction, then load the stored approval for the operation ID. Match the trusted caller identity and the exact order, line, amount in cents and policy revision.
2. Check for a stored receipt. An authorized retry can read the result of an already committed operation after the approval expires. For a new write, read the clock inside the transaction and require `now < expires_at`.
3. In one transaction, file the approved pending request, mark the approval consumed, and store the receipt. Return the receipt after commit. If the caller received no reply, use the same operation ID to recover it.

**Primary documentation.** SQLite's `BEGIN IMMEDIATE` acquires the write transaction up front. A competing writer can receive `SQLITE_BUSY`. In the lab the second worker uses a zero-second timeout to record that branch, waits for the first commit, and retries the same operation. The database connection context manager commits the writes on successful exit. [SQLite transactions](https://sqlite.org/lang_transaction.html#deferred_immediate_and_exclusive_transactions) · [Python 3.12 sqlite3](https://docs.python.org/3.12/library/sqlite3.html#how-to-use-the-connection-context-manager)

## Check the saved replay

| Scenario | Check | Recorded effect |
|---|---|---|
| Worker exits after staging writes, before commit | Reopen the database in the parent process. | Zero consumed approvals, pending requests and receipts. The original operation can run once on retry. |
| Worker exits after commit, before replying | Reopen the database, retry after expiry, and compare with the saved receipt. | One consumed approval, one pending request and one receipt. All three remain unchanged after retry. |
| Two worker processes resume the same approved operation | Hold the first write transaction open until the second observes `SQLITE_BUSY`, then allow it to recover the result. | Both workers exit successfully and return the same receipt for the one pending row. |
| Missing approval, awaiting a decision, denial, actor mismatch, payload mismatch or expiration | Hold the operation ID constant and inspect the three tables after each attempt. | All six cases leave zero consumed approvals, pending requests and receipts. The test suite also varies order, line and policy revision independently. |
| Two approved operations have the same proposal values | Seed a second operation with its own approval, then file it. | Two distinct pending requests and receipts in this fixture. |

**Scope.** The approvals and operator identity are fixtures. A real caller must establish identity before this transaction. The lab checks the approval's recorded policy revision, with live policy revalidation outside its scope. The process exits skip Python cleanup on purpose and exercise local database recovery. The only business effect is a pending request in one SQLite file. [Python process exit](https://docs.python.org/3.12/library/os.html#os._exit) · [SQLite atomic commit](https://sqlite.org/atomiccommit.html)


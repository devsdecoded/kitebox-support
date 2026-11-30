# Exercise 03 — Would you ship this support assistant?

You own the next Kitebox release. One version writes a free-text reply. The other asks for source IDs and hands the ticket to support when its checks fail. Hand in a short release note with a decision, a number and the first ticket you would investigate.

Run the commands from the course repo, in the Python environment used for its exercises. All inputs are on disk. You can use the saved data without starting a model.

## 1. Grade two tickets before you see the verdicts

```sh
python -m exercises.03-evals.trace un-05
python -m exercises.03-evals.trace ret-02
```

For each ticket, read the question, reference, passages and two replies. Would you want each reply sent? On the Texas return, copy the line in the first passage that answers the question. Compare its source ID with the rejected IDs. Describe the difference character for character. Then reveal the saved grades by adding `--grades` to either command.

## 2. Decide whether to ship

Write down your prediction first. Replay the saved scorecard.

```sh
python -m lessons.l03_evals.report
```

Record the number that passed only with the new version, the number that passed only with the original, and the net change in passes. Compare answerable questions with questions that require a handoff. Which group accounts for the loss?

Then run the replay again with partial replies counted as passes, which it prints, and note whether your decision changes. Use a tolerance of one percentage point. Look at the upper end of the paired interval and decide whether the candidate clears that rule. Fill in your release note before opening the answer key.

```text
Decision and one number:
Ticket and passage:
What went wrong:
Smallest fix to try, and how to test it:
```

## 3. Test your decision

```sh
python -m pytest -q exercises/03-evals
```

Open `test_03_evals.py`. Its final assertion passes when the gate **holds** this candidate. To see how a deployment would behave, run the actual gate. For this saved release it exits with code 1, which stops a deployment job.

```sh
python -m evals.gate results/l08/plain.graded.json results/l08/grounded.graded.json --tolerance 0.01
```

<details>
<summary>Answer key and one change to investigate</summary>

**Hold, under the strict rule.** The candidate gained 32 passes and lost 131. That is 99 fewer on the same 705 questions. The upper end of the 95% paired interval is a loss of 10.6 percentage points. The allowed loss is one point. The new version gets three more unanswerable questions right and loses 102 passes on answerable ones.

For `un-05`, an unsupported statement about PlayStation compatibility becomes a handoff. For `ret-02`, rank one says the window runs from the delivery date. The accepted ID would be `returns-us#6`. The model supplied `[returns-us#6]`, including the brackets. All five proposed IDs have that problem. The checker accepted none, so it had sufficient reason to send the handoff. The saved output does not expose every intermediate field.

If partial replies count as passes, the same comparison shows a 1.7 point drop with an interval from -4.0 to +0.6, and the gate would not hold the release. The hold rests on the rule that a reply missing a condition fails, so state that rule in the release note.

The replay prints how far this repair can go: of the 128 handoffs the checker made, 26 carried only bracketed IDs that named supplied passages, and 13 of the 131 lost answers are among them. The other losses need their own traces.

A small development test could feed the checker a correctly cited answer with one surrounding pair of brackets. Require exact membership in the supplied source IDs after stripping that one pair. Add a second example with an unknown ID that must still fail. The saved headset case also proposed bracketed IDs that refer to real passages. Verify that unsupported compatibility still leads to a handoff. Whether a passage exists and whether it supports a claim are two different checks. After validating the change on development cases, compare both versions on fresh, grouped holdout questions. These 705 saved questions have already been inspected.

For an extra grading challenge, open `prd-02` without grades, mark the price yourself, then add `--grades`. Record the mismatch separately from the original scorecard. A change to the rubric belongs on both runs.

</details>

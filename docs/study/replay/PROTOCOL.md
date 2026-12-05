# Verify a range lead after handoff

This session tests whether a recipient can verify a shared-holder lead using a replay link and using a table. Each tool provides the same numbering assignments for the same flagged ranges in the published graph slice. The study measures the narrower task of validating an exact relationship from an existing note.

## Setup

1. Recruit eight people comfortable with spreadsheets or reviewing records. Stop after eight eligible completed sessions and report any withdrawals separately. Treat this as a small follow-up study.
2. Use `cases.csv` and open one row at a time. For Dropnet, prepare `https://ikooq.github.io/dropnet/#review=START.OTHER.OCN` using its three values. For tables, open `ranges.csv` before the session, then read out those same values and let the participant filter the table. `ranges.csv` contains all numbered assignments for flagged ranges in the browser graph from FTC filings dated October 9 to November 12, 2026. Import ranges and OCNs as text.
3. Rotate through these four orders twice. Set A in Tables then Set B in Dropnet. Set B in Tables then Set A in Dropnet. Set A in Dropnet then Set B in Tables. Set B in Dropnet then Set A in Tables. Use the four cases in the assigned set in file order.
4. Demonstrate with the public `771999.689999.965H` case in both tools before timing. Keep the demo tab and table open throughout. For scored tasks, open each replay link only when the timer starts. Restart with an unscored practice task after a tool setup failure and log the incident.

## Script and scoring

Ask the same question each time. “The handoff says these two flagged ranges share the stated OCN. Can you verify that exact claim from this snapshot? Answer verified or unverified. If verified, name the shared OCN.” Start timing when the participant gets the case. Stop at their final answer or 90 seconds. Avoid hints and record their first final answer. In either condition every range in the case exists in the table. An unverified result means the claimed relationship could not be shown in this snapshot.

Keep the answer key for the coordinator until the session ends.

| Case | Correct answer |
| --- | --- |
| A1 | Verified, 965H |
| A2 | Unverified, the ranges have different holders |
| A3 | Verified, 9533 |
| A4 | Unverified, both share 839J and the claim says 965H |
| B1 | Unverified, the ranges have different holders |
| B2 | Verified, 029F |
| B3 | Unverified, both share 839J and the claim says 8826 |
| B4 | Verified, 965H |

Keep an anonymous local record per task with session ID, order, tool, case, elapsed seconds, answer, correctness, timeout and technical incident. Score a verified answer only if it names the correct OCN. Count timeouts as incorrect and record 90 seconds. Record a task started but stopped by a technical incident as an operational failure, and report the counts and reason by tool. Leave unavailable elapsed times blank.

Publish per-tool correct answers out of all assigned tasks and the paired time difference from each participant's median in each tool. Show both the number of paired timings available and the number of technical failures. Count a faster median without lost accuracy as promising for this specific verification task. Report all outcomes, including slower or less accurate ones. Keep participant-level records private.

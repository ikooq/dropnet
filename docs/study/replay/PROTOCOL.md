# Verify a range lead after handoff

This session tests whether a recipient can verify a shared-holder lead using a replay link and using a table. Each tool provides the same numbering assignments for the same flagged ranges in the published graph slice. The study measures the narrower task of validating an exact relationship from an existing note.

Give participants the [participant instructions](PARTICIPANT.md) and the current case only. This coordinator guide contains the answer key.
Use the [session kit](SESSION-KIT.md) to invite volunteers and organize the eight sessions.

## Setup

1. Recruit eight people comfortable with spreadsheets or reviewing records. Stop after eight eligible completed sessions and report any withdrawals separately. Treat this as a small follow-up study.
2. Use [cases.csv](cases.csv) and open one row at a time. For Dropnet, prepare `https://ikooq.github.io/dropnet/#review=START.OTHER.OCN` using its three values. For tables, open [ranges.csv](ranges.csv) before the session, then read out those same values and let the participant filter the table. `ranges.csv` preserves the original study assignments, including every practice and scored range, from FTC filings dated October 9 to November 12, 2026. Import ranges and OCNs as text. Check that both tools agree on the practice case and that the table can be filtered before timing begins.
3. Rotate through the four orders below twice. Use the four cases in the assigned set in file order. If someone withdraws, give their replacement the same order.
4. Demonstrate with the public `771999.689999.965H` case in both tools before timing. Keep the demo tab and table open throughout. For scored tasks, open each replay link only when the timer starts. Restart with an unscored practice task after a tool setup failure and log the incident.

| Order | First | Second |
| --- | --- | --- |
| 1 | A in Tables | B in Dropnet |
| 2 | B in Tables | A in Dropnet |
| 3 | A in Dropnet | B in Tables |
| 4 | B in Dropnet | A in Tables |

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

## Record and score

Copy [results-template.csv](results-template.csv) outside the repository before entering data. Tell participants that participation is voluntary and that only aggregate outcomes will be shared. Use anonymous IDs such as `P01`. Keep names, recordings, account information, phone numbers and free-text incident notes out of the CSV. Store any consent records separately. Do not use Issues or pull requests to collect replies.

Enter one row per assigned case. Use `tables` or `dropnet` in `tool`, and keep the participant's order fixed. Record these outcomes:

| `status` | `elapsed_seconds` | `answer` and `answer_ocn` | `incident` |
| --- | --- | --- | --- |
| `answered` | Measured seconds, or blank if unavailable | `verified`, `unverified`, or `unsure`. For `verified`, record the four-character code, or leave it blank if none was given in that format. | Blank |
| `timeout` | `90` | Blank | Blank |
| `technical_failure` | Measured seconds if available | Blank | `connection`, `browser`, `spreadsheet`, `moderator`, or `other` |
| `withdrawn` | Blank | Blank | Blank |

If a participant withdraws and permits use of their records, mark outstanding cases `withdrawn`. Report withdrawals separately from the completed-session analysis. If they ask you to delete their records, honor that request and track only the anonymous withdrawal count separately. Keep tool setup incidents before a timed task in the private coordinator log.

From the repository root, run:

```text
python -m scripts.summarize_replay_study /path/outside/repo/results.csv
```

The script scores the first recorded answer against the fixed assignments. Incorrect, unsure, timeout and technical failure count in the assigned-task denominator for completed sessions. It includes 90-second timeouts in the timing analysis. For each participant with all four times in both tools, it subtracts their table median from their Dropnet median. Negative values favor Dropnet. A technical failure or missing time excludes that participant from the paired timing analysis while retaining their outcomes for accuracy. It prints aggregate counts only.

Publish per-tool correct answers out of all assigned tasks and the paired time difference from each participant's median in each tool. Show both the number of paired timings available and the number of technical failures. Count a faster median without lost accuracy as promising for this specific verification task. Report all outcomes, including slower or less accurate ones. Keep participant-level records private.

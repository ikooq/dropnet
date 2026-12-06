# Run the Dropnet recipient pilot

Use this kit with the [coordinator protocol](PROTOCOL.md). Share the invitation and the [participant instructions](PARTICIPANT.md). Keep the answer key and future cases with the coordinator.

## Invitation

> I'm inviting people who are comfortable with spreadsheets or reviewing records to try a short study. You'll check eight claims about pairs of phone-number ranges, using a spreadsheet for some and a browser tool for others. Please allow about 20 minutes on a computer with a browser and access to a spreadsheet app. Participation is voluntary, you can stop at any time, and we'll share only aggregate results. We won't ask for your phone number or account details. If you'd like to take part, reply privately with two times that work for you and your time zone.

## Schedule eight sessions

| Session ID | Order | First tool and case set | Second tool and case set |
| --- | --- | --- | --- |
| P01 | 1 | Tables A | Dropnet B |
| P02 | 2 | Tables B | Dropnet A |
| P03 | 3 | Dropnet A | Tables B |
| P04 | 4 | Dropnet B | Tables A |
| P05 | 1 | Tables A | Dropnet B |
| P06 | 2 | Tables B | Dropnet A |
| P07 | 3 | Dropnet A | Tables B |
| P08 | 4 | Dropnet B | Tables A |

Copy the slot list into private notes outside the repository. Track each slot's order, time with time zone, and status. Keep booking contacts separate from the scoring CSV. If someone withdraws, assign the replacement a new session ID and reuse the same order. Stop after eight eligible completed sessions.

## Before each session

1. Open the [participant instructions](PARTICIPANT.md), the [table](ranges.csv), and the [practice link](https://ikooq.github.io/dropnet/#review=771999.689999.965H). Import `range` and `prefix_holder_ocn` as text. Confirm both tools agree on the practice case and that table filtering works.
2. Copy [results-template.csv](results-template.csv) outside the repository. Open the [case list](cases.csv) privately and prepare a 90-second timer. Keep the table and demo open throughout the session.
3. Confirm willingness to participate, demonstrate the same practice case in both tools, and present assigned cases one at a time in file order. Follow the protocol's exact prompt. Start timing when the participant receives the case and open a scored Dropnet link only then. Record the first final answer or the protocol's timeout or incident code. Keep raw notes and responses private.

## After the sessions

Run `python -m scripts.summarize_replay_study <path-to-private-results.csv>` from the repository root. Verify the completed count and order totals, along with missing times, timeouts, and failures, before reporting aggregate results. Follow the protocol for withdrawals and report the outcomes even if Dropnet is slower or less accurate.

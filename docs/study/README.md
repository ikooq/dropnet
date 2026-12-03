# Running the analyst test (moderator guide)

About 30 minutes per participant, 3 to 5 participants. The full rules are in [PROTOCOL.md](PROTOCOL.md); this page is
what you do.

## Once, before the first session

1. Check the demo can answer the timing tasks: in `key.json`, `answerable_in_demo` must be `true` for T3 and T6.
   If not, run the study without T3 and T6 (four tasks), remove those rows from the recording file, and note why.
2. On the laptop the participant will use:
   - open `A-complaints.csv` and `A-holders.csv` in a spreadsheet (Excel, LibreOffice or Google Sheets), each in its
     own tab or window;
   - open https://ikooq.github.io/dropnet/ in a browser and wait until the page has fully loaded;
   - print [HANDOUT.md](HANDOUT.md) for the participant (definitions and answer format, no tasks);
   - print or show [TASKS.md](TASKS.md), one question at a time (cover the others). **Never show `key.json`.**
3. Have [SHEET.md](SHEET.md) printed or open for yourself, and a clock with seconds.
   Record the demo revision before the first session and use that revision for all participants. The demo's
   **Find a six-digit range** control opens any range in the browser graph slice, including both timing cases.
4. Copy [results-template.csv](results-template.csv) to `docs/study/results.csv`. It has 24 blank answer rows
   in the scheduled order for P1–P4. Fill in the existing rows as each session runs.

## Each session

1. Say: *"This is a test of a tool, not of you. I record only your participant number, times and answers, nothing
   about you. You can stop at any time. Is that OK?"* Continue only after a clear yes.
2. Give them [HANDOUT.md](HANDOUT.md), read the three definitions aloud, and leave the sheet in view.
3. Follow the participant's row in the order table of [SHEET.md](SHEET.md):
   - first condition: say which one (A, the spreadsheets; B, the Dropnet page), do the warm-up with 866-771-6581
     (help freely, nothing is recorded), then the three tasks;
   - for each task: show the question, note the start time, stop when they give a final answer, note the end time
     and the answer as said, then ask "how sure are you, 1 to 5?";
   - at 4 minutes, stop: the answer is `timeout`;
   - do not help or hint during scored tasks;
   - then the second condition the same way.
4. Thank them. Note only technical problems.

## After all sessions

1. Check that each completed task has start and end times, the answer, and confidence. Remove unused participant rows
   if you ran three sessions. Keep the CSV with the moderator.
2. Run `python scripts/study.py score docs/study/results.csv`. It writes `RESULTS.md` and `RESULTS.json`.
3. Use the aggregate results from `RESULTS.md` in EVIDENCE, the README and the submission. The task breakdown
   shows accuracy and median time for the shared-holder question separately. Keep the per-answer CSV and JSON
   with the moderator.

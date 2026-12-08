# Runbook: scoring the pre-registered forward test

The lists in this folder were frozen on 2026-11-23. The test set is fixed in [README.md](README.md): every FTC daily
file dated after 2026-11-19 and available on **2026-12-08**. Run these steps after December 8 closes in US Eastern time, and before about
2026-12-31: the FTC page lists only the last ~25 business days, so later the first test files drop off it.

## Timetable for the December 8 FTC snapshot

"Available on 2026-12-08" is read in US Eastern time, the FTC's. Capture the final inputs just after that day closes
so that the full December 8 window is covered. December 9 is the team's internal target. The official submission
deadline is December 11, 2026 at 6:00 p.m. PST (December 12 at 07:00 in Qyzylorda). [Official rules](https://relate.devpost.com/rules)

| When (US Eastern) | Local UTC+5 | Step | Time it took in the rehearsal |
|---|---|---|---|
| Just after Dec 9, 00:00 | Just after Dec 9, 10:00 | 1–2: update, download the test files through the Dec 8 cutoff | 30 s (22 files listed) |
| right after | | 3: dry run, then the real run | 5 s |
| right after | | 4: add the result sentence to README, EVIDENCE, devpost | 10–15 min by hand |
| right after | | 5: `check-claims --graph`, pytest, commit, push | 3 min |
| within the hour | | pull request, CI (~1 min), merge, GitHub Pages (~1 min) | 10 min |
| before the deadline | | Devpost: re-read the text, submit | — |

Allow about an hour in all. A full rehearsal on 2026-11-28, in a throwaway worktree with `today` set to 2026-12-08 and
no push, ran steps 1–5 in 3 min 19 s and passed every check.

Nothing below changes the frozen lists, the rule or the hypotheses. `check` refuses to run if a frozen list no longer
matches its hash in `manifest.json`, and `check-claims` reports the same.

Commands are for PowerShell in the repository folder; on macOS/Linux use `source .venv/bin/activate`.

## 1. Update and activate

```powershell
git switch main
git pull
.venv\Scripts\Activate.ps1
git switch -c result/forward-test
```

## 2. Download the test files

```powershell
python -c "from pathlib import Path; from dropnet.ftc import fetch; print(len(fetch.fetch(Path('data/ftc/after-freeze'))))"
```

This downloads every daily file the FTC page lists into `data/ftc/after-freeze/` (gzipped, once). `check` uses only
the files dated after 2026-11-19 and up to 2026-12-08; others in the folder are ignored. The FTC does not publish a
file every weekday (there is none for 2026-11-20), so gaps are normal.

## 3. Score

A dry run first, outside the prediction folder, to read the numbers:

```powershell
python scripts/preregister.py check --prediction docs/prediction --test-dir data/ftc/after-freeze --out-dir data/ftc/after-freeze/out
```

Then the real run, which writes the published files:

```powershell
python scripts/preregister.py check --prediction docs/prediction --test-dir data/ftc/after-freeze --out-dir docs/prediction
```

It writes:

- `docs/prediction/result-2026-12-08.json`: the scores and the three hypotheses with `passed: true/false`. In the same
  release, set `PUBLISHED_PREDICTION_RESULT` in `docs/app.js` to `prediction/result-2026-12-08.json?v=<new version>`.
  The browser reads the file only after this explicit publication step.
- `docs/prediction/REPORT-2026-12-08.md`: the same as a short table.

Until December 8 closes in US Eastern time the script marks the result `"complete": false` and refuses to write into `docs/prediction`, so a
partial count cannot be published by mistake.

## 4. Update the texts, whatever the outcome

Use the numbers from `REPORT-2026-12-08.md`: the "Filed after the training cutoff (Nov 18)" row (numbers only, numbers + geographic
ranges, lift). Add this exact sentence to **README.md**, **docs/EVIDENCE.md** and **docs/devpost.md**, with the
shares to one decimal and the lift as written in the JSON:

> Pre-registered forward test (result): 5.0% → 21.0% (4.19×).

(Example numbers; use yours.) That row is the pre-registered set: complaints filed after Nov 18, some before the
lists were frozen on Nov 23. Report the "Filed after the freeze (Nov 23), secondary" row next to it, by that name, and
never call the first row "after the freeze". After it, say in plain words which hypotheses passed and which failed, with a link to
`docs/prediction/REPORT-2026-12-08.md`. If a hypothesis failed, say so in the first sentence about the test, not
lower down. Do not re-run with other files, other dates or other thresholds.

Where to put it:

- README: after the "One case" paragraph.
- EVIDENCE: replace the "Pre-registered forward test" row in the claims table with the result and keep the link to
  this folder.
- devpost: in "What we measured", after the fresh-data rows.

## 5. Check and publish

```powershell
python -m dropnet check-claims --graph
python -m pytest
git add data/ftc/after-freeze/*.csv.gz docs/prediction/result-2026-12-08.json docs/prediction/REPORT-2026-12-08.md README.md docs/EVIDENCE.md docs/devpost.md
git commit -m "Pre-registered forward test: result"
git push -u origin result/forward-test
```

`check-claims` fails if:

- a frozen list changed (its SHA-256 differs from `manifest.json`);
- the published `result-*.json` is a dry run (`"complete": false`);
- README, EVIDENCE or devpost lacks the result sentence, or states numbers that differ from the JSON.

Commit the test files so anyone can re-run step 3 and get the same numbers. Then open a pull request into `main`;
after it is merged, GitHub Pages shows the result in the "pre-registered test" section of the demo.

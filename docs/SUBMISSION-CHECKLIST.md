# Submission checklist (not part of the Devpost text)

Deadline: 2026-12-09. Check the exact hour on the Devpost page. The forward test is scored on 2026-12-08 first:
see [prediction/RUNBOOK.md](prediction/RUNBOOK.md).

## Before you open the form

1. The video is under 2:00, uploaded (YouTube unlisted or Vimeo) and plays without signing in.
2. Replace the "Video: coming before Dec 9" badge and its `VIDEO_LINK_BEFORE_SUBMITTING` comment in `README.md`
   with the linked badge the comment shows, and the same line in `docs/devpost.md` with the video URL.
3. In `docs/devpost.md`, "AI-assisted development": keep the **Video** line only if you recorded the screen and the
   voice yourself. If any voice or footage was generated, say which; if there is no video, delete the line.
4. If the forward test has been scored, its result sentence is in README, EVIDENCE and devpost (RUNBOOK step 4).
5. Run, and get `claims: OK` from both:

   ```powershell
   python -m dropnet check-claims --graph
   python -m dropnet check-claims --submission
   ```

6. Merge everything into `main` and open https://ikooq.github.io/dropnet/#n=7719990716 in a private window.

## Form fields

| Field | What to enter |
|---|---|
| Project name | Dropnet |
| Elevator pitch | the **Tagline** line of `docs/devpost.md` (under 200 characters) |
| About the project | `docs/devpost.md` from "In short" to the end |
| Built with | the "Built with" section of `docs/devpost.md` |
| Try it out | https://ikooq.github.io/dropnet/ and https://github.com/ikooq/dropnet |
| Video demo | the video link |

## Image gallery, in this order (the first is the cover)

1. `docs/img/demo.gif`: 15-second walk-through in the public demo (number, its two holders, the range graph, a range
   sharing the holder's OCN, the carrier table)
2. `docs/img/demo-check.png`: number check with the flag date, the prefix holder, the 1,000-block assignee and the
   ranges sharing OCN 965H ("7 of 606 shown")
3. `docs/img/app-graph.png`: a range linked to other flagged ranges through its holder
4. `docs/img/holders.png`: who holds flagged ranges
5. `docs/img/demo-early.png`: the 365-826 timeline
6. `docs/img/app-lookup.png`: a number's prefix holder and 1,000-block assignee
7. `docs/img/architecture.png`: data flow (Devpost does not take SVG)

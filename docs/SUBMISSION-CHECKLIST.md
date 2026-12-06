# Submission checklist (not part of the Devpost text)

Internal target: December 9, 2026. The official deadline is December 11, 2026 at 6:00 p.m. PST
(December 12 at 07:00 in Qyzylorda). [Official rules](https://relate.devpost.com/rules)

The forward test uses FTC files through December 8. See the [runbook](prediction/RUNBOOK.md) for when to score it.

## Before you open the form

1. Lead with the [shared-holder check](https://ikooq.github.io/dropnet/#review=771999.689999.965H) and keep the [full number walkthrough](https://ikooq.github.io/dropnet/#n=7719990716) as the second demo link.
2. If adding an optional video, record and edit it yourself, keep it at or under two minutes, check that it plays
   without a login, and disclose how you made it in the submission.
3. If the forward test has been scored, add its result to README, EVIDENCE and the submission following the runbook.
4. Run both checks and look for `claims: OK`:

   ```powershell
   python -m dropnet check-claims --graph
   python -m dropnet check-claims --submission
   ```


## Check the live demo after publication

1. Open the [worked example](https://ikooq.github.io/dropnet/#n=7719990716) in a private window. Check that the
   result lists FRACTEL as the prefix holder and ONVOY as the 1,000-number block assignee.
2. Select **Open range 771-999 in graph**, then choose **689-999** under the ranges sharing OCN 965H.
3. Select **Back to number result**, then **Copy review summary**. Open its range-only link in a fresh tab and verify
   that it names FRACTEL and OCN `965H`. Select **Inspect the replay in Cypher** and check the `689999` result.
4. Open the [same ranges with a different claimed OCN](https://ikooq.github.io/dropnet/#review=771999.689999.839J).
   Check that the demo reports the claimed and actual OCNs separately.

The [Public demo health workflow](https://github.com/ikooq/dropnet/actions/workflows/demo-health.yml) runs the
browser walkthrough on Chromium, Firefox and WebKit.

## Form fields

| Field | What to enter |
|---|---|
| Project name | Dropnet |
| Elevator pitch | the **Tagline** line of `docs/devpost.md` (under 200 characters) |
| About the project | `docs/devpost.md` from "In short" to the end |
| Built with | the "Built with" section of `docs/devpost.md` |
| Try it out | https://ikooq.github.io/dropnet/#review=771999.689999.965H and https://ikooq.github.io/dropnet/#n=7719990716 |
| Video demo | Optional if using the working demo link |

## Image gallery, in this order (the first is the cover)

1. `docs/img/demo-holder-walkthrough.png` shows FRACTEL, ONVOY and the link to 689-999 in the public demo.
2. `docs/img/demo.gif` shows the 15-second walkthrough (number, its two holders, the range graph, a range
   sharing the holder's OCN, the carrier table)
3. `docs/img/demo-check.png` shows the number check with the flag date, the prefix holder, the 1,000-block assignee and the
   ranges sharing OCN 965H ("7 of 606 shown")
4. `docs/img/app-graph.png` shows a range linked to other flagged ranges through its holder.
5. `docs/img/holders.png` shows the carrier ranking.
6. `docs/img/demo-early.png` shows the 365-826 timeline.
7. `docs/img/architecture.png` shows the data flow.

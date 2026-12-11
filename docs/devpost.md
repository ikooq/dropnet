# Dropnet

**Tagline:** Dropnet helps analysts decide which phone ranges to review by connecting FTC complaints and NANPA carrier assignments in Relate.

**Code:** https://github.com/ikooq/dropnet

## In short

1. **[Verify a shared holder](https://ikooq.github.io/dropnet/#review=771999.689999.965H).** Relate checks whether
   `771-999` and `689-999` share FRACTEL's OCN `965H`. Inspect the query in Cypher, or try
   [the same ranges with a wrong OCN](https://ikooq.github.io/dropnet/#review=771999.689999.839J).
2. **[See a queue decision for 283-202](https://ikooq.github.io/dropnet/triage/#week=2026-10-23&budget=500&view=queue&order=complaints&range=283202).**
   Change **Rank by** to **Complaints with holder tie-break**. `283-202` moves from 402nd to 501st, one place outside
   the 500-range budget. [`510-370`](https://ikooq.github.io/dropnet/triage/#week=2026-10-23&budget=500&view=queue&order=holder&range=510370)
   moves from 508th to 359th and enters the queue. Each range had four eligible numbers and four complaints before that week.
3. **[Check the evidence](https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#review-budget-replay).**
   Both examples later reached the flagging threshold. At 500 places per week the holder tie-break yielded 1,019 later
   flags against 1,004 across four weeks, with a decrease in one week. These are outcomes in a historical replay of unverified complaints.

**The problem.** Most numbers in FTC unwanted-call complaints are reported only once, so a list of reported numbers is always a step behind.

**The idea.** The six-digit number ranges behind those numbers keep coming back. Dropnet puts the FTC complaints, numbers, ranges and the carriers NANPA lists as their holders into one Relate graph, so an analyst can see a range build up and follow it to its holder and that holder's other flagged ranges.

**The result.** On complaints filed after Nov 2, rules learned before then matched 4.3% with repeat numbers alone and 14.3% with flagged ranges added. A simple range ranking does as well (14.5%), so the gain is from watching ranges; Dropnet's value is the graph around each one. The forward test scored FTC files through Dec 8 with lists frozen on Nov 23. A post-hoc equal-budget control on that forward cohort also favored the simple ranking (18.54% vs. 17.93%); it did not change the registered verdicts.

**The limits.** Complaints are unverified, caller ID can be faked, numbers can be ported, and the data contain no independent labels for legitimate calls. The false-positive cost of acting on a range is unknown. NANPA assignments use the November 27, 2026 snapshot, which is later than some complaints; the holder on a complaint date is unverified, and an assignment does not identify the caller. A range or holder is a lead for a person to check; Dropnet never blocks anything.

[Try the example, no install](https://ikooq.github.io/dropnet/#n=7719990716) · [Every result, its method and its limits](https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md)

## Inspiration

Thousands of Americans report unwanted calls to the FTC every day, and each report names one caller ID, so the usual answer is a blocklist of numbers. But 92% of the 248,930 reported numbers in our window were reported exactly once: callers move on before a list catches up. What repeats is the **range** a number comes from, its first six digits, and that only shows when the reports are connected.

## What it does

Dropnet loads 296,273 real FTC Do Not Call complaints into one Relate graph: `Report → Number → Block (six-digit range) → Area code`, plus complaint category and consumer state, and joins every US range to NANPA's numbering records: `Block → HELD_BY → Carrier`, `Block → IN_RATE_CENTER → RateCenter`, `Number → IN_SUBBLOCK → SubBlock → ASSIGNED_TO → Carrier`.

- **Check a number.** The page looks up any reported number in the browser and shows its range as a grid of 10,000 numbers, with the reported ones lit, and for a flagged range the day it was flagged: for 771-999, "Flagged on Oct 16; 47 of 53 numbers were first reported after that day" ([try it](https://ikooq.github.io/dropnet/#n=7719990716)).
- **Watch a range get flagged.** A timeline shows one range flagged on Oct 19, then 323 numbers nobody had reported yet appearing in it.
- **See who holds the flagged ranges.** The app ranks carriers by flagged ranges per 100 ranges they hold, opens one carrier's ranges, rate centers and complaint categories, and follows a range through its holder to other flagged ranges. It also tells the holder of a six-digit range apart from the carrier a 1,000-number block inside it was assigned to. The public demo carries a slice of the graph and says so: "Flagged ranges sharing OCN 965H: 10 of 606 shown (the demo holds 225 of 6,091 flagged ranges)", with the [full list as a CSV](https://github.com/ikooq/dropnet/blob/main/docs/data/flagged-ranges-by-ocn.csv).
- **Test a rule first.** The what-if writes candidate range rules in a Relate transaction, counts the complaints they match, then rolls back.
- **Give agents the same context.** An MCP server and a Claude Code hook return a number's evidence with a caution about faked caller IDs before an agent answers.

## What we measured

| Test | Numbers only | Numbers + ranges |
|---|---:|---:|
| **Hold-out:** rules learned before Nov 2, matched against the 103,620 complaints filed after | 4.3% | **14.3%** |
| **Same, calls made after Nov 2** (92,712; filing date ≠ call date) | 3.5% | **12.7%** |
| **Fresh data:** 29,549 complaints filed Nov 13–16, after our snapshot ended | 3.6% | **13.2%** |
| **Fresh data, calls in the new period** (21,834) | 3.3% | **11.8%** |

**Pre-registered forward test (result): 4.0% → 17.9% (4.4873×).** All three registered hypotheses passed on 13
archived FTC daily files: 5.1694× on the call-date subset, and 22,332 of 154,414 complaints about numbers never seen
in training (14.46%) fell in a frozen geographic range. The primary filing window begins after the Nov 18 training
cutoff and includes complaints from before the Nov 23 public freeze. In the secondary post-freeze cohort, coverage
was 3.4% → 16.5% (4.9189×); it did not decide the registered verdicts. These are matches to unverified complaints,
not prevented calls, proven fraud or evidence about the person who called. [Full report, frozen lists and source
hashes](https://github.com/ikooq/dropnet/tree/main/docs/prediction)

**What the gain comes from.** At the same budget of 2,872 geographic ranges, simply ranking ranges by how many distinct numbers were reported matched 14.52%, against Dropnet's 14.31% (523.6 vs. 516.0 matches per million possible numbers). The gain comes from watching ranges instead of numbers, not from our filter; the filter leaves out reports whose caller ID copies the consumer's own area code, a common sign of a faked local number; its effect on the people whose numbers are faked was not measured. So our ranking does not beat the simple one. We now publish [that simple ranking](https://ikooq.github.io/dropnet/data/simple-geographic-ranking.csv) as a separate historical coverage-oriented option. It does not replace frozen rules; what Dropnet adds is the graph around each range: why it is flagged, who holds it and which other ranges share that holder. [Equal-budget comparison](https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#equal-budget-comparison)

On the published forward cohorts, a separately run, **post-hoc** equal-budget control used 5,765 geographic ranges
per method and the same frozen repeat numbers. The naive ranking matched 30,406 of 163,971 later filings (18.54%);
Dropnet matched 29,392 (17.93%). The naive ranking also matched more reports in the call-date and post-public-freeze subsets. This is not an added
pre-registered hypothesis and does not change their outcomes. [Method and all three cohorts](https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#post-hoc-control-on-the-published-forward-cohorts)

**How holder context changes a review queue.** Across four fixed seven-day windows at 500 review places per week, using the holder to break exact ties yielded **1,019 later flags vs. 1,004** with complaints alone. The weekly changes were 0, +14, +2 and −1. At 1,000 places per week, both queues yielded 1,866. This replay measures later FTC complaint flags. A holder issued numbers; it is not the caller. [Replay and limits](https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#review-budget-replay)

**Control for the tie-break itself.** If ranges tied on both earlier complaint counts were ordered randomly, the exact expected yield at 500 places would be **1,010.76** across the four weeks. The holder order exceeds that by 8.24 later flags; one week is worse. A range may occupy a place in several weeks, and the NANPA holder snapshot is later than the replay dates. [All 12 week-by-budget results](https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#review-budget-replay)

**Holder context in the full graph.** Four of the 15 holders with the most flagged ranges hold at least 20 flagged ranges per 100 they hold. In the earlier November 2 comparison, unflagged ranges held by the ten leading holders became flagged later 7.5% of the time, against 2.1% for others (3.7×). The association was 1.22× (1.14–1.31) after matching on earlier complaints and area code. [Method and limits](https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#who-holds-flagged-ranges)

- **Early warning:** replaying 239,932 complaints day by day with only the previous days' knowledge, a number blocklist knew 2.6% of them, the range rule 11.9%. 23,726 numbers first appeared in a range Dropnet had already flagged.
- **Frozen-list evaluation:** on Nov 23 we froze the rule's output (5,765 geographic ranges, 23,740 repeat numbers) with SHA-256 hashes, the test set and the pass marks. The unchanged lists are scored on FTC files available through Dec 8 using complaints filed after Nov 18, a window that begins before the public commit. [Protocol](https://github.com/ikooq/dropnet/blob/main/docs/prediction/README.md)
- **Not one lucky split:** ranges led from all 27 start days we tried, by at least 2.6×.
- **A second agency, with a fair control:** 49 of our 50 largest ranges also appear in the FCC's complaint data, against 9% of random ranges. No unflagged range had as many FTC complaints as these largest ranges. We matched flagged ranges with unflagged ones in the same bins for FTC complaint counts and distinct reported-number counts, using the same area code or falling back to the same state when no area-code match was available. Flagged ranges appeared in FCC complaints 1.54× as often (1.43–1.67; 4,110 of 6,091 flagged ranges had a match). [Method](https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#fcc-cross-check-with-a-fair-control)
- **Search (optional local embeddings, `pip install -e .[semantic]`):** the right complaint category in 78% of the top 10 results, against 29% for full-text alone.
- **A real agent:** without Dropnet, Claude Code (Haiku) answered "unknown" for 37 of 40 numbers and advised blocking all 14 whose caller ID matched the consumer's area code. With Dropnet's MCP tool, its answers followed the evidence in 39 of 40. This measures agreement with our rules, not ground truth.
- **A blinded human look:** one reviewer who reports a background in suspicious-call analysis and did not help build Dropnet rated 10 of 10 strong ranges and 1 of 10 controls worth investigating.
- **A timed pilot:** Four participants gave 10 correct answers out of 12 with each tool. One task lacked an end time,
  so the secondary timing comparison used three complete pairs. Median task time was 76 seconds with spreadsheets
  and 85 seconds with Dropnet. Some session procedures could not be verified. The pilot did not establish a speed
  or accuracy advantage. The separate [shared-holder handoff study](https://github.com/ikooq/dropnet/blob/main/docs/study/replay/PROTOCOL.md)
  is prepared but has no participant results. [Pilot methods and limits](https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#analyst-pilot)

The price: the geographic rules cover about 28.7 million possible numbers. Dropnet ranks ranges for a person to decide; it never blocks anything.

## How we built it on Relate

- **One file is the product.** `data/ftc.rl` holds 296,273 reports, 248,930 numbers, 96,126 ranges, and the NANPA numbering assignments. It is compacted with `relate clone --to-snapshot-format parquet`.
- **Cypher does the detection:** ranges, carriers ranked by the flagged ranges they hold, ranges linked through a shared holder, a network of 15 ranges that hit the same area codes on the same days, and the what-if in a rolled-back transaction.
- **Every surface Relate offers:** the embedded Python engine, WebAssembly in the browser (in a Web Worker, so the number lookup answers before the graph is built and still works if the graph cannot load), Bolt, the HTTP Query API, MCP, full-text and vector indexes with `SEARCH`, and our own command extension, `relate run dropnet-ftc`, which turns raw FTC files into the same 6,091 ranges in 33 seconds.

## Challenges

- Fairness to people whose numbers are faked shaped the method: ranges use only reports whose caller area code differs from the consumer's.
- Filing date is not call date: 10,766 later-filed complaints described earlier calls, so every test was re-run on call dates.
- An extension writing 5,000 rows per statement exited silently with code 0; the handshake's `maxRowsPerStatement` (1,000) was the limit. We documented it for the Relate team.

## Limitations

Complaints and caller IDs are unverified, and an area-code match only suggests spoofing. A range is a screening signal, not proof of fraud or of a common operator. Range holders come from NANPA's current files, numbers can be ported, and toll-free and Canadian ranges have no holder in them. The data hold no legitimate calls, so a range rule's cost to legitimate callers can't be measured. The windows are short, and the human review is one person on 30 cases. The timed pilot was small and its results were inconclusive. The matched holder signal (1.22×) rests on one month of data. Effects on legitimate callers remain unknown.

## Built with

relate, cypher, python, fastapi, webassembly, mcp, claude-code, cytoscape.js, fastembed, ftc-open-data, nanpa-numbering-data

## AI-assisted development

Built with substantial help from AI coding agents (Claude Code by Anthropic, and a second coding agent for parts of the interface and review), as the rules allow.

- **My own work:** the idea and the choice of data (FTC and FCC complaints, NANPA numbering records); the direction of every step: I set the tasks, read and accepted or rejected the agents' changes, and checked the results; part of the code, written by hand; and the blinded expert review of 30 ranges, which I organised with an outside reviewer.
- **AI-assisted:** much of the code, the tests and the documentation, running the evaluations, and the demo page.
I am responsible for the result, including its originality and license compliance.

# Evidence index

![Data flow: FTC reports and NANPA assignments into Relate, with FCC complaints used separately for evaluation](img/architecture.svg)

This diagram follows the FTC product. The repository also contains an archived synthetic complaint pipeline used for
earlier research; it does not supply the FTC results or the public demo. FCC complaints are an independent cross-check,
not records loaded into `data/ftc.rl`.

Every number in the README and the submission, where it is stored, and how to reproduce it. Run the commands from the
repository root after `pip install -e .`.

| Claim | Result file | Reproduce |
|---|---|---|
| Hold-out: 4.3% → 14.3% (22.0% with toll-free) of 103,620 later complaints | `data/ftc/eval.json` (`baseline`, `dropnet_geographic`, `dropnet`) | `python -m dropnet ftc-eval` |
| Equal budget of 2,872 geographic prefixes: Dropnet 14.31%, naive 14.52% | `data/ftc/eval.json` (`dropnet_geographic`, `naive_geographic`) | `python -m dropnet ftc-eval --split 2026-11-02` |
| Post-hoc forward control at 5,765 geographic prefixes: 17.93% for Dropnet versus 18.54% for the simple ranking | Frozen lists and archived FTC files through Dec 8 | `python -m scripts.preregister compare-naive --prediction docs/prediction --test-dir data/ftc/after-freeze` |
| Same, on call dates after the split: 3.5% → 12.7% | `data/ftc/time_audit.json` | `python -m dropnet.ftc.time_audit` |
| Fresh data after the snapshot: 3.6% → 13.2% (3.3% → 11.8% by call date) | `docs/evaluation/fresh-ftc-2026-11-18.json`, [report](evaluation/fresh-ftc-2026-11-18.md) | `python scripts/evaluate_fresh_ftc.py --train-dir data/ftc/raw --test-dir data/ftc/fresh-2026-11-18` |
| Early warning: 2.6% vs 11.9% replayed day by day; 4,713 ranges, median 14 days; 23,726 numbers seen first in a flagged range | `data/ftc/eval.json` (`early_warning`) | `python -m dropnet ftc-early-warning` |
| Pre-registered forward test (result): 4.0% → 17.9% (4.4873×). All H1–H3 passed: H2 5.1694×; H3 22,332 of 154,414 unseen-number complaints (14.46%). Main cohort: 163,971 complaints filed after the Nov 18 training cutoff, including some before the Nov 23 public freeze. Secondary post-freeze cohort: 3.4% → 16.5% (4.9189×). Matches are not proven fraud or prevented calls. | [Report](prediction/REPORT-2026-12-08.md), [JSON](prediction/result-2026-12-08.json), frozen manifest and `data/ftc/after-freeze/` with 13 CSV hashes, archived FTC index and HTTP headers | `python -m scripts.preregister verify --prediction docs/prediction --test-dir data/ftc/after-freeze` |
| 27 of 27 start days, lift ≥ 2.6×; bootstrap intervals; threshold sweep; ablations | `data/ftc/eval.json` (`robustness`) | `python -m dropnet ftc-robustness` |
| Random-range control: 20.3% vs 4.4% | `data/ftc/eval.json` (`controls`) | `evaluate.controls(conn, "2026-11-02")` in `dropnet/ftc/evaluate.py` |
| FCC cross-check: 49 of 50 largest ranges vs 9% random. In the matched comparison, flagged ranges appear 1.54× as often (1.43–1.67). For 4,110 of 6,091 flagged ranges, controls match both the complaint-count and distinct-number-count bins, by area code or by state when no area-code match is available. | `data/ftc/eval.json` (`fcc_crosscheck`, `fcc_crosscheck_matched`), `data/fcc/` | `crosscheck.crosscheck(...)`; `python -m dropnet ftc-fcc-matched` |
| Hybrid search: 0.78 vs 0.29 precision at 10 on 14 descriptions | `data/ftc/search_eval.json` | `dropnet/ftc/semantic.py` (`evaluate`), needs `pip install -e .[semantic]` |
| Range holders: flagged ranges per 100 ranges held, e.g. 21.2 for one carrier vs 1.0 for Verizon Wireless | `data/ftc/eval.json` (`carriers`) | `python -m dropnet ftc-numbering --eval-only` |
| Holder as an early signal: unflagged ranges of the 10 leading holders flagged later 7.5% vs 2.1% (3.7×; 3.2×–4.1× over 4 start days); 1.22× (1.14–1.31) after matching on earlier complaint and distinct-number counts, by area code or by state when needed | `data/ftc/eval.json` (`carrier_prior`, `carrier_prior_splits`, `carrier_prior_adjusted`) | `python -m dropnet ftc-numbering --eval-only` |
| Real agent, 40 numbers, with and without the MCP tool | `data/ftc/live_agent_eval.json` | `python -m dropnet ftc-live-agent-eval` (calls the `claude` CLI) |
| Blinded review of 30 ranges by one reviewer | [validation-study/EXPERT_REVIEW.md](validation-study/EXPERT_REVIEW.md) | protocol in [validation-study/PROTOCOL.md](validation-study/PROTOCOL.md) |
| Seven-day review queues with equal budgets and exact complaint ties | [Recorded results](triage/results.json) and weekly queue exports | `python -m scripts.review_queue --check docs/triage/results.json --queues docs/triage` |
| Relate extension: 296,273 reports → 6,091 ranges in 33 s | — | `python -m dropnet relate-ext`, then `relate run dropnet-ftc --path data/ftc/raw -d graph` |

Not evidence, kept as a record: the two review rounds in [independent-review/](independent-review/README.md) (see the
note at the top of each report).

The coverage results measure matches against unverified FTC complaints. The data lack independent labels for
legitimate calls and a count of all calls, so the results cannot measure harm to legitimate callers. The project
does not verify fraud or block calls.

**False-positive cost is unknown.** A six-digit prefix contains up to 10,000 possible phone numbers, but this is
an address-space size, not a count of active lines or legitimate calls. Estimating the false-positive rate of a
range-wide action would require an independent sample of legitimate calls or numbers and a defined action, neither
of which is in the FTC complaint files. Complaint matches alone cannot supply that denominator. Dropnet therefore
offers manual-review leads and does not recommend automatically blocking a prefix. The published comparison
measures complaint coverage, not harm avoided or collateral harm.

For the forward result, the FTC index was archived on Dec 9 after the Dec 8 US Eastern cutoff. It listed all 13
weekday files in the fixed window. Each archived CSV matched a fresh response from its FTC URL; all 13 server
`Last-Modified` headers were before the cutoff. Those headers corroborate the snapshot but cannot prove when a file
first appeared in the index or rule out a later FTC revision. The primary filing cohort includes some complaints
from before the Nov 23 public commitment; the separate post-freeze cohort is descriptive and does not set H1–H3.

## Equal-budget comparison

Both range methods start with the same repeat-number rules and add exactly 2,872 geographic NPA-NXX prefixes. The naive method ranks prefixes by the number of distinct caller IDs in training, retaining area-code matches. It breaks ties by prefix. Dropnet selects prefixes with at least five distinct caller IDs after excluding area-code matches. Both methods use only pre-split complaints to select rules.

| Method | Matches | Share of later filings | Possible numbers covered | Matches per million possible numbers |
|---|---:|---:|---:|---:|
| Repeat numbers only | 4,496 | 4.34% | 11,968 | 375,668.4 |
| Repeat numbers + Dropnet geographic prefixes | 14,825 | 14.31% | 28,730,391 | 516.0 |
| Repeat numbers + naive geographic prefixes | 15,043 | 14.52% | 28,730,239 | 523.6 |

The prefix budgets are equal. The exact address-space capacities differ by 152 numbers because a repeat number already inside a selected prefix is counted once. The denominator is possible numbers covered by rules. Multiple complaints about one number can each count as a match. These figures measure complaint coverage, with no estimate of legitimate-call traffic or of verified fraud. The naive rule matched slightly more complaints on this hold-out, so Dropnet's ranking is not better at finding complaints: the gain over repeat numbers comes from watching prefixes at all. The comparison supports investigating prefixes and leaves the value of the area-code filter for analyst triage open. The public demo also offers the simple ranking as a coverage-oriented option; it is a post-hoc presentation of the historical control, not a change to frozen or pre-registered rules. What Dropnet adds beyond the ranking is the graph around each prefix: the complaints that flagged it, its NANPA holder and 1,000-block assignee, and the other flagged prefixes that share that holder.

### Post-hoc control on the published forward cohorts

After the registered forward result was published, we applied the same naive ranking to its archived training numbers:
count distinct reported numbers per geographic six-digit prefix, retain area-code matches, sort ties by prefix, and
take exactly **5,765** prefixes. Both methods use the same **23,740** frozen repeat-number rules. The scorer first
verifies the published result against the archived FTC files; it does not rewrite the frozen lists, the result, the
report, or the three registered verdicts. This comparison was **not pre-registered**.

| Forward cohort | Complaints | Dropnet matches | Naive matches |
|---|---:|---:|---:|
| Filed after Nov 18 training cutoff | 163,971 | 29,392 (17.93%) | 30,406 (18.54%) |
| Called and filed after Nov 18 | 145,031 | 23,645 (16.30%) | 24,695 (17.03%) |
| Filed after Nov 23 public freeze; secondary | 121,207 | 20,020 (16.52%) | 20,854 (17.21%) |

In the primary cohort, matches per million possible numbers covered were **509.7** for Dropnet and **527.2** for the
naive ranking. The naive rule matched more complaints in every cohort. Neither method measures verified fraud,
legitimate calls, or an analyst's decisions. The result strengthens the conclusion that the coverage gain comes
from watching prefixes, not from Dropnet's prefix ranking. Reproduce it with:

```text
python -m scripts.preregister compare-naive --prediction docs/prediction --test-dir data/ftc/after-freeze
```

### How the area-code filter changes the selected prefixes

Across the **29 frozen training files** through the Nov 18 filing cutoff, the two methods selected **3,909 of the same
5,765 prefixes**. Each method selected another **1,856** prefixes absent from the other list. All **1,856** prefixes
selected only by the simple ranking fell below the five-number threshold after matching-area-code complaints were
excluded. Reapplying the simple ranking without those complaints also replaced **1,856** of its selections at the
same budget. A number with both matching and other complaints still counts once after the filter.

The diagnostic verifies the original training files against the manifest and reads no later complaints. It shows
how much the filter changed the selection. Fraud rates, legitimate-call impact and analyst accuracy remain unmeasured.

```text
python -m scripts.preregister training-selection --prediction docs/prediction data/ftc/raw data/ftc/fresh-2026-11-18 data/ftc/fresh-2026-11-23
```

## FCC cross-check with a fair control

The FCC takes its own consumer complaints, separately from the FTC. 49 of the 50 largest flagged ranges also appear in
FCC complaints with a caller ID in the range, against 9% of random reported ranges. Random ranges are a weak control:
the 50 largest flagged ranges had 207 or more FTC complaints each, and no unflagged range had more than
143, so busier ranges would be expected to reach the FCC more often whatever Dropnet's rule says. Those 50
ranges have no fair twin (0 of 50 could be matched).

So each flagged range is compared only with unflagged ranges in the same stratum: the same bin of FTC complaints
(1, 2, 3-4, 5-9, 10-19, 20-49, 50-99, 100+), the same bin of distinct reported numbers (1, 2, 3-4, 5-9, 10-19, 20+),
and the same area code, or the same state where the area code has no match. Across 533 strata, 29.3% of the
flagged ranges and 16.7% of their unflagged twins appear in FCC complaints: flagged ranges reach the FCC
1.54× as often (1.43–1.67; 4,110 of 6,091 flagged ranges have such a twin) (Mantel-Haenszel risk ratio, 95% interval from resampling ranges within each stratum).
The 1,981 flagged ranges without a twin, mostly the busiest ones, are left out of this comparison.

## Who holds flagged ranges

The graph joins each US range to the carrier NANPA lists as its holder (`Block → HELD_BY → Carrier → PART_OF → CarrierGroup`,
NANPA files dated 2026-11-27). Counting flagged ranges per holder is one Cypher traversal; dividing by the ranges each
holder has across the whole numbering plan shows which holders are over-represented:

| Holder | Ranges held (all of NANP) | Flagged ranges | Flagged per 100 held |
|---|---:|---:|---:|
| FRACTEL, LLC | 2,858 | 606 | 21.2 |
| IP HORIZON LLC | 630 | 131 | 20.8 |
| ONVOY, LLC | 12,913 | 915 | 7.1 |
| BANDWIDTH.COM CLEC, LLC | 4,820 | 305 | 6.3 |
| T-MOBILE USA, INC. | 7,584 | 108 | 1.4 |
| CELLCO PARTNERSHIP DBA VERIZON WIRELESS | 17,691 | 178 | 1.0 |
| NEW CINGULAR WIRELESS PCS, LLC | 18,816 | 159 | 0.8 |

![The holder table in the browser demo](img/holders.png)

The large carriers hold many flagged ranges because they hold many ranges. A few smaller holders hold far
more flagged ranges than their size predicts.

**Holder as an early signal.** From complaints before 2026-11-02 only, each holder gets a rate: flagged ranges per
range held (holders with at least 100 ranges). The 10 highest are the leaders. Then, among the 61,384 geographic
ranges that had a complaint before the split but were not flagged, 9,002 belong to a leader. Once later
complaints are added, 7.5% of those become flagged against 2.1% of the other
52,382 (3.7×). 686 of the 1,841 newly flagged ranges belong to a leader.
The same test from other start days and with 25 leaders:

| First test day | Leaders | Leaders' open ranges flagged later | Others | Lift |
|---|---:|---:|---:|---:|
| 2026-10-20 | 10 | 22.3% | 7.0% | 3.2× |
| 2026-10-20 | 25 | 19.5% | 6.2% | 3.2× |
| 2026-10-26 | 10 | 13.7% | 4.0% | 3.4× |
| 2026-10-26 | 25 | 12.0% | 3.5% | 3.5× |
| 2026-11-02 | 10 | 7.5% | 2.1% | 3.7× |
| 2026-11-02 | 25 | 6.6% | 1.7% | 3.8× |
| 2026-11-06 | 10 | 4.3% | 1.1% | 3.8× |
| 2026-11-06 | 25 | 3.9% | 0.9% | 4.1× |

**Adjusted for what the complaints already showed.** The comparison above does not account for the leaders' open
ranges already having more complaints. So each open range is compared only with ranges in the same stratum: the same
number of distinct numbers counted for flagging before the split (0, 1, 2, 3–4; five would have flagged it), the same
number of complaints (1, 2, 3–5, 6+), and the same area code, or the same state where an area code has no match. The
lift is the Mantel–Haenszel risk ratio across strata, with a 95% interval from resampling ranges within each stratum
(200 draws). Ranges with no match in the other group are left out and counted.

| First test day | Unadjusted, compared ranges | Matched | 95% interval | Ranges compared |
|---|---:|---:|---:|---:|
| 2026-10-20 | 3.17× | 1.57× | 1.50–1.64 | 29,707 of 32,711 |
| 2026-10-26 | 3.36× | 1.30× | 1.23–1.36 | 42,884 of 47,728 |
| 2026-11-02 | 3.59× | 1.22× | 1.14–1.31 | 56,187 of 61,384 |
| 2026-11-06 | 3.69× | 1.19× | 1.07–1.31 | 63,560 of 69,053 |

Most of the 3.7× was the complaints already there: matched, the leaders' ranges are flagged later 1.22× (1.14–1.31) after
matching as often, still above 1 on every start day. For an analyst who ranks the open ranges by the complaint signal and
reviews the first N, using the holder only to break ties changes how many of them are flagged later (split 2026-11-02):

| Ranges reviewed | Flagged later, complaints only | With the holder breaking ties |
|---:|---:|---:|
| 100 | 48 | 50 |
| 500 | 270 | 302 |
| 1,000 | 569 | 587 |

Limits: the holders come from the November 27, 2026 NANPA snapshot, not from the complaint dates. The public
monthly NANPA activity reports aggregate by area code and cannot verify the holder of a particular six-digit
range on a past complaint date. An assignment could have changed. Numbers can be ported, and caller ID can be faked, so
a holder is not the caller and this is no finding of wrongdoing. Some holders provide numbers to many unrelated
customers. Toll-free and Canadian ranges have no holder in these files. NANPA lists one name with a typo variant
(`ONVOY, LLCV`) that is counted as a separate holder.

## Review budget replay

Four consecutive seven-day windows start on Oct 16, Oct 23, Oct 30 and Nov 6, 2026. At the start of each week,
both queues contain geographic ranges with a known NANPA holder and at least one earlier FTC report that have
yet to reach the flagging threshold. The comparison uses queues of 100, 500 or 1,000 ranges. Both rank first by
the number of distinct caller IDs eligible for flagging and then by total prior complaints. The baseline then
sorts by prefix. The second queue uses membership in the ten holder groups with the highest fraction of
already-flagged ranges (minimum 100 ranges held) before sorting by prefix. Each week uses only earlier complaints
to build the two queues. The outcome is crossing the five-number threshold by the end of that week's filing window.

At 500 candidates per week the queues caught 1,004 and 1,019 later flags respectively across 2,000 review places.
The four weekly changes were 0, +14, +2 and −1. At 100 candidates per week the totals were 218 and 220. At 1,000
they were both 1,866. The public replay shows how many candidates enter or leave each queue and how many of
each group were later flagged. It includes one example from each side, preferring a range flagged later and then
choosing the highest rank in the queue where it qualified. The examples illustrate the changes and the totals
include every swap. The examples flagged by the end of the replay link to their range graph in the full demo
snapshot. The graph can include complaints filed after the selected week. [Open the October 23 comparison](https://ikooq.github.io/dropnet/triage/#week=2026-10-23&budget=500)

To isolate the tie-break, a third control randomizes order **only among candidates tied on both earlier eligible
numbers and earlier complaint counts**. Its result is the exact expectation, not one sampled shuffle: every group
fully inside the budget contributes all its later flags, and at the boundary the remaining places contribute their
fraction of the group's later flags. Later flags never set the order. The table gives all 12 preselected
week-by-budget comparisons; decimals are expected counts rather than observed ranges.

| Week starting | Places | Complaints, prefix tie-break | Holder tie-break | Random exact ties, expected |
|---|---:|---:|---:|---:|
| Oct 16 | 100 | 80 | 81 | 80.17 |
| Oct 23 | 100 | 58 | 59 | 57.77 |
| Oct 30 | 100 | 47 | 47 | 47.38 |
| Nov 6 | 100 | 33 | 33 | 33.00 |
| Oct 16 | 500 | 335 | 335 | 333.93 |
| Oct 23 | 500 | 268 | 282 | 272.52 |
| Oct 30 | 500 | 219 | 221 | 222.71 |
| Nov 6 | 500 | 182 | 181 | 181.60 |
| Oct 16 | 1,000 | 551 | 553 | 546.82 |
| Oct 23 | 1,000 | 485 | 485 | 487.00 |
| Oct 30 | 1,000 | 449 | 442 | 445.81 |
| Nov 6 | 1,000 | 381 | 386 | 380.03 |
| Sum, overlapping weeks | 100/week | 218 | 220 | 218.32 |
| Sum, overlapping weeks | 500/week | 1,004 | 1,019 | 1,010.76 |
| Sum, overlapping weeks | 1,000/week | 1,866 | 1,866 | 1,859.65 |

At 500 places, the holder order exceeds this random-tie expectation by 8.24 later flags across the four weeks.
One week is worse than both controls. The same range can appear in multiple weeks, so sums are review-place
counts, not independent cases or evidence of a measured human benefit. The November 27 NANPA holder snapshot is
later than all four replay weeks. This controls only the ordering of exact ties, not that historical assignment
mismatch or unobserved legitimate calls.

The earlier 302 vs. 270 example used Nov 2, followed candidates through the remaining snapshot, and let
holder context break ties in distinct eligible numbers before total complaints. This replay uses a fixed
horizon and lets holder context break only exact ties on both complaint counts.

[Open the complete October 23 queue](https://ikooq.github.io/dropnet/triage/#week=2026-10-23&budget=500&view=queue&order=holder).
Choose either order and any budget to inspect or download every selected range, including both ranks and the
holder's tie-break status. Each linked range shows the inputs to its position and complaints by filing day
before the selected week. The queue uses the November 27 NANPA snapshot and holds later filing outcomes in
the separate historical comparison.

This is a retrospective replay on one FTC snapshot. A range can occupy a review place in consecutive weeks.
The results describe queue yield on later unverified complaints, which can include spoofed caller IDs.
Current NANPA assignments may differ from assignments on the filing dates. The replay does not measure how
quickly people work, the accuracy of fraud decisions, or impact on legitimate callers.

To reproduce with the checked-in graph:

```bash
python -m scripts.review_queue --check docs/triage/results.json --queues docs/triage
```

## Analyst pilot

Four participants attempted six tasks each, using both the FTC and NANPA spreadsheets and the Dropnet demo.
Answers were marked against the fixed key. [Study protocol](study/PROTOCOL.md)

| Measure | Spreadsheets | Dropnet |
|---|---:|---:|
| Correct answers, all four participants | 10 of 12 | 10 of 12 |
| Median seconds per task, three participants with complete timing | 76 | 85 |

The difference in accuracy was 0 percentage points (95% participant bootstrap interval from −25 to +25).
One task lacked an end time. The timing result is a secondary comparison on three complete pairs. The ratio of
Dropnet to spreadsheet median time was 1.12 (95% interval 0.75–1.77). On those same three pairs, accuracy was
8 of 9 for spreadsheets and 7 of 9 for Dropnet.

The status of spreadsheet access during the task with missing timing could not be established. Some warm-up
sequencing and independent completion could not be verified. With those limitations and the small sample, the pilot
did not establish an advantage in either speed or accuracy. The raw records are held privately.

The [shared-holder handoff protocol](study/replay/PROTOCOL.md) tests a narrower task with valid and invalid OCN claims
against the same assignments in a table. No sessions or results from that follow-up study have been reported. The
historical review-queue replay above is not a substitute for measured analyst accuracy or time.

## Numbering data and queries

The full database, `data/ftc.rl`, contains the FTC snapshot and the matching US central office codes and thousands-block records from the [NANPA reports](https://www.nanpa.com/reports/thousands-block-reports/region). The three files in `data/nanpa/` contain the extracted inputs for this graph. Run `python -m dropnet ftc-numbering` with the Relate CLI installed to apply the checked-in inputs. Adding `--fetch` downloads the current files and can change assignments. The FTC timeline for `365-826` refers to a Canadian range, outside the US assignment extract.

- `Block → HELD_BY → Carrier` gives the six-digit code holder by OCN. `Block → IN_RATE_CENTER → RateCenter` gives the rate center.
- `Number → IN_SUBBLOCK → SubBlock → ASSIGNED_TO → Carrier` gives the assignee of a thousand-number block where the source provides one. A block can be assigned to a different carrier than the code holder.
![Checking 771-999-0716 in the local app: the prefix holder and the 1,000-block assignee, from NANPA](img/app-lookup.png)

![Range 771-999 opened from that result: its holder (green) links it to other flagged ranges with the same OCN (blue)](img/app-graph.png)

- The local UI can rank OCNs by distinct flagged ranges and traverse from one range through its holder to related ranges. Shared assignment describes numbering administration. Portability and caller-ID spoofing limit attribution, and a rate center describes the numbering resource rather than the caller's location.

### Full flagged-range CSV

[Download `flagged-ranges-by-ocn.csv`](data/flagged-ranges-by-ocn.csv) to see the flagged ranges with known NANPA
prefix holders in the full snapshot. The browser graph covers a smaller slice. The `ocn` column is the prefix
holder's Operating Company Number, and `range` is a six-digit prefix (area code plus exchange).
In a spreadsheet, use the CSV import dialog and set both columns to Text to preserve the original codes,
including leading zeros. Filter `ocn` for the exact text `965H` to list FRACTEL's flagged prefixes. The fields
describe numbering assignments and cannot establish who made a call or whether anyone acted improperly.

## Agents and MCP

`.mcp.json` starts Dropnet's read-only MCP tools (`assess_number`, `carriers`, `carrier_detail`, `ftc_campaigns`,
`search_ranges`, `whatif_block`, `read_cypher`, ...) and `relate serve --mcp` on the same file. It needs the `dropnet`
command on PATH, so start `claude` from the activated virtual environment. The Claude desktop app does not see the venv;
add a local entry once:

```bash
claude mcp add --scope local dropnet -- <repo>/.venv/Scripts/python.exe -m dropnet mcp   # .venv/bin/python on macOS/Linux
```

## Reproducibility and disclosure

- `python -m dropnet ftc-build` rebuilds from the local FTC files. `--fetch` adds current reports. `python -m dropnet site` regenerates the browser data. `python -m pip install -e ".[dev]"` and `python -m pytest` run the tests.
- The local app uses a full embedded Relate store and supports transactions and `.rl` case export. The public WebAssembly demo uses a smaller derived graph and a browser lookup. Bolt and HTTP Query API v2 examples are in [bolt.py](../dropnet/ftc/bolt.py). The `dropnet-ftc` Relate command extension is in [relate_ext](../dropnet/relate_ext/).
- Optional semantic search uses local embeddings and a graph filter. The benchmark requires `pip install -e ".[semantic]"`. The FTC workflow and configured read-only Relate MCP server require no model or API key.
- FTC and FCC supply public complaint data. NANPA supplies numbering assignments. `data/dropnet.rl` is the archived synthetic research dataset and is separate from every FTC result and the supported FTC interface.
- AI coding tools assisted implementation, tests, evaluation and writing. The project is MIT-licensed. The [submission disclosure](devpost.md#ai-assisted-development) says which parts were mine and which were AI-assisted. The app server is intended for a trusted local machine.

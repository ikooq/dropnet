# Dropnet — follow the pattern, not just the number

**An open-source investigation tool for unwanted-call patterns.** Dropnet connects 296,273 FTC complaint records with NANPA numbering assignments in an embedded Relate graph, so analysts can explore a reported phone number, its six-digit range, and related carrier holdings.

[![Try the live browser demo](https://img.shields.io/badge/Live_demo-Try_in_browser-167a66?style=for-the-badge)](https://ikooq.github.io/dropnet/#n=7719990716)
[![Reproduce the evidence](https://img.shields.io/badge/Evidence-Reproducible-394a62?style=for-the-badge)](docs/EVIDENCE.md)
[![CI](https://github.com/ikooq/dropnet/actions/workflows/ci.yml/badge.svg)](https://github.com/ikooq/dropnet/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[![Public Dropnet demo showing FRACTEL, ONVOY, and the related range 689-999](docs/img/demo-holder-walkthrough.png)](https://ikooq.github.io/dropnet/#n=7719990716)

**[Explore the demo](https://ikooq.github.io/dropnet/#n=7719990716)** · **[Compare the review queues](https://ikooq.github.io/dropnet/triage/)** · **[Run locally](#run-locally)**

> **Important:** FTC complaints are unverified, caller ID can be spoofed, and number assignments do not identify who made a call. Dropnet helps prioritize *manual investigation*; it does not prove fraud or block callers.

**Result:** 4.3% → 14.3% of later complaints matched when flagged ranges join the number list (a simple range ranking:
14.5%, so the gain is from watching ranges, not from our ranking). A post-hoc control on the published forward
cohort also favored the simple ranking, 18.54% to 17.93%. The graph adds context for manual review; its effect on
analyst decisions is not yet established.

## Contributing

We welcome work on Python, tests, documentation, the browser demo, accessibility, and reproducibility.
[Try the live demo](https://ikooq.github.io/dropnet/), browse [open issues](https://github.com/ikooq/dropnet/issues), or filter for
[good first issues](https://github.com/ikooq/dropnet/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) and
[help wanted](https://github.com/ikooq/dropnet/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22).
The [contributor guide](CONTRIBUTING.md) covers setup, and its [pull request section](CONTRIBUTING.md#send-a-pull-request)
walks through submitting a change.

## Why investigate ranges?

Most reported caller IDs appear only once. Looking at the first six digits can reveal clusters that an exact-number list misses. Dropnet then connects those ranges to **NANPA-listed holders**, assignments, complaint evidence and nearby graph relationships.

| Evidence from the documented historical evaluation | Result |
| --- | --- |
| FTC complaint records in the project dataset | **296,273** |
| Unique reported phone numbers | **248,930** |
| Later complaints matched by repeat-number rules | **4.3%** |
| Later complaints matched with flagged geographic ranges added | **14.3%** |
| Equal-budget simple range ranking | **14.5%** |

The improvement over number-only rules comes from **including ranges**, not from Dropnet's ranking outperforming a simple one. The public demo now offers the [simple count ranking as a CSV](docs/data/simple-geographic-ranking.csv) for coverage-oriented review at the same historical budget. These are complaint matches—not verified scams or prevention rates. [Methods, equal-budget comparison and caveats](docs/EVIDENCE.md#equal-budget-comparison).

## Try the demo in 60 seconds

1. **[Check the example number 771-999-0716](https://ikooq.github.io/dropnet/#n=7719990716)** to see reports and the surrounding six-digit range.
2. **Open range 771-999 in graph.** Follow FRACTEL's OCN `965H` to the related range `689-999`.
3. **Run the traversal in Cypher.** Return to the number result, expand **The Cypher behind this**, and select **Run this traversal in Cypher**. Look for `689999` in the result.
4. **Copy review summary.** The recipient can [verify the shared-holder relationship again](https://ikooq.github.io/dropnet/#review=771999.689999.965H) in Relate. The link contains two range prefixes and the claimed OCN.

[Open the full review queue](https://ikooq.github.io/dropnet/triage/#week=2026-10-23&budget=500&view=queue&order=holder) · [Compare historical results](https://ikooq.github.io/dropnet/triage/) · [Inspect the evidence](docs/EVIDENCE.md)

![Short walkthrough of Dropnet's browser demo](docs/img/demo.gif)

### How it works

```text
FTC complaints ──> Reported numbers ──> Six-digit ranges
                                            │
NANPA numbering assignments ────────────────┘
                                            │
                                   Relate graph (Cypher)
                                     /       |       \
                              Browser     Local app    MCP tools
                              (WASM)      (Python)     for agents
```

The public demo runs in the browser, with no account or API key. For the full graph and optional agent integrations, see [Run locally](#run-locally) and [How it uses Relate](#how-it-uses-relate).

## What it found

**One number.** 92% of the 248,930 phone numbers in 296,273 FTC complaints were reported exactly once. Rules learned
from complaints before Nov 2 matched **4.3%** of the 103,620 later complaints filed on or after Nov 2 with repeat
numbers alone and **14.3%** with 2,872 flagged ranges added. Ranges picked simply by how many numbers were reported
from them matched **14.5%** and ours **14.3%**.

**One case.** Dropnet flagged range `365-826` on Oct 19. Over the next 24 days, **323 numbers** from it appeared in
complaints for the first time. No list of numbers could have held them; the range was already flagged.

**Forward test.** Pre-registered forward test (result): 4.0% → 17.9% (4.4873×). All three registered
hypotheses passed on 13 archived FTC files through Dec 8: the call-date subset reached 5.1694×, and 14.46% of
complaints about never-seen numbers fell in a frozen geographic range. The primary filing window starts after the
Nov 18 training cutoff and includes complaints from before the Nov 23 public freeze; the separate post-freeze
cohort reached 3.4% → 16.5% (4.9189×). These are matches to unverified complaints, not prevented calls or proof
about a caller. [Result, source hashes and limitations](docs/prediction/REPORT-2026-12-08.md)

**Why a graph.** Dropnet links ranges to their NANPA-listed holders where a matching assignment is available. One
traversal shows that four of the 15 holders with the most flagged ranges hold 20 or more flagged ranges per 100 they
hold, against about 1 for the three
largest wireless carriers, and that unflagged ranges of the leading holders became flagged later 3.7 times as often as
others. The ratio falls to 1.22× (1.14–1.31) after matching on earlier complaint and distinct-number counts, using the
same area code or falling back to the same state. In a fixed seven-day replay across four weeks, adding a holder
tie-break at **500 review places per week** yielded **1,019 later flags vs. 1,004** with complaints alone. The weekly changes were 0, +14, +2
and −1. At 1,000 places per week, both queues yielded 1,866. [Try the replay](https://ikooq.github.io/dropnet/triage/)

As a control for the holder tie-break itself, random ordering within exact ties would yield **1,010.76** later flags
in expectation at 500 places per week, compared with 1,019 for the holder order. This is an historical comparison
of overlapping review places, not a measured gain in analyst speed or accuracy. [All 12 comparisons](docs/EVIDENCE.md#review-budget-replay)

A range or a holder is a lead for a person to check, not proof: complaints are unverified, caller ID can be faked, and
numbers can be ported. Assignments use the November 27, 2026 NANPA snapshot; the assignment on a complaint date is
unverified. FTC data contain no independent legitimate-call labels, so the false-positive cost of a range action is
unknown. Dropnet never blocks anything.

## Judge FAQ

**Caller ID can be faked. Doesn't that break this?** Dropnet excludes complaints with an explicit match between the
caller and consumer area codes when flagging a range. Complaints with missing consumer area codes remain eligible.
An area-code match can be a signal of spoofing. Caller identity remains unverified, including when a range has a
listed holder.
[Who holds flagged ranges](docs/EVIDENCE.md#who-holds-flagged-ranges)

**What about legitimate callers in a flagged range?** A range covers up to 10,000 possible numbers. The FTC complaint
data lack independent labels for legitimate calls and a count of all calls, so the false-positive cost of acting on
a range is unknown. Dropnet ranks leads for manual review, and a what-if counts matching complaints.
[Limits](docs/EVIDENCE.md#equal-budget-comparison)

**Your ranking doesn't beat a simple one. Why use it?** Right: at the same budget, ranking ranges by how many numbers
were reported from them matched slightly more. The gain is from watching ranges at all. Our filter leaves out reports
whose caller area code matches the consumer's, a common sign of a faked local number; whether that helps the people whose
numbers are faked was not measured. The value is the graph around each range.
[Equal-budget comparison](docs/EVIDENCE.md#equal-budget-comparison)

**What does Relate give that a table doesn't?** One file holds complaints, numbers, ranges and their NANPA holders as a
graph: one Cypher traversal goes number → range → holder → that holder's other flagged ranges, what-ifs run in a
transaction that is rolled back, and the same graph runs in the browser (WebAssembly), behind MCP for agents and over
Bolt. [How it uses Relate](#how-it-uses-relate)

**Why does the local app take about 10 seconds the first time?** Relate opens the 89 MB file while holding Python's
GIL, so the server waits during that first load. The page itself appears at once and later requests are fast. The
browser demo shows the number lookup before its smaller graph finishes loading; graph time varies with device and network.

**What did the analyst pilot find?** Four participants answered **10 of 12** tasks correctly with each tool. In a
secondary comparison using the three participants with complete timing, the medians were **76 s with spreadsheets**
and **85 s with Dropnet**. One task end time was missing, and some aspects of session conduct could not be verified.
The pilot did not establish a speed or accuracy advantage. [Pilot methods and limits](docs/EVIDENCE.md#analyst-pilot)

**What is still open?** The holder signal is 1.22× (1.14–1.31) after matching on earlier complaint and distinct-number
counts, by area code or by state when needed. It rests on one month of data. The study could not measure effects on
legitimate callers. The [shared-holder handoff study](docs/study/replay/PROTOCOL.md) is prepared but has no participant
results yet; the pilot
above is the only timed comparison with spreadsheets and does not show a human speed or accuracy benefit.
[Evidence index](docs/EVIDENCE.md)

**How can I check the results myself?** `python -m dropnet ftc-eval` reprints the hold-out table. `python -m dropnet
check-claims` verifies selected headline claims against stored results. EVIDENCE lists the source files and
reproduction commands.
The test uses lists frozen on Nov 23 and scores FTC files through Dec 8. It reports the post-freeze filing subset separately.
[Evidence index](docs/EVIDENCE.md) · [Pre-registration](docs/prediction/README.md) ·
[Post-hoc simple-ranking control](docs/EVIDENCE.md#post-hoc-control-on-the-published-forward-cohorts)

## Run locally

Python 3.10 or later. No API key, no database server: the graph is the checked-in file `data/ftc.rl` (89 MB, so the
clone takes a minute or more).

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e .
python -m dropnet serve
```

Windows PowerShell can use the virtual environment directly, including when script activation is disabled:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m dropnet serve
```

Open [localhost:8000](http://127.0.0.1:8000). The page appears at once and the data about 10 seconds later (see the
FAQ). Then:

1. Type `771-999-0716` in **Check a reported number** and press **Assess**. The result shows **FRACTEL, LLC** as the
   prefix holder (OCN `965H`, 606 flagged out of 2,858 prefixes it holds) and **ONVOY, LLC** as the assignee of the
   1,000-number block. (The browser demo's button is called **Check**.)
2. In **Who holds flagged ranges**, open a carrier to see its flagged ranges, rate centers and complaint categories.
3. Click **Open range 771-999 in graph** in the number result, then choose a range under **Flagged ranges sharing OCN
   965H**. Run a what-if, or download the case as its own `.rl` file.

### Evaluation and tests

Run the commands below from the repository root.

`serve` keeps its terminal busy. Run these in a second terminal with the venv activated (or stop `serve` with Ctrl+C
first):

```bash
python -m dropnet ftc-eval          # the hold-out table
python -m dropnet check-claims      # verifies selected headline claims against stored results
python -m scripts.review_queue --check docs/triage/results.json --queues docs/triage
python -m pip install -e ".[dev]"   # required once before the tests: installs pytest
python -m pytest
```

Some optional integration tests also need a Relate CLI matching the installed `relate-db` version. An older CLI on
Windows is ignored rather than used to write a store the Python engine cannot read; those tests are skipped when a
matching CLI is unavailable. The checked-in graph and the commands above do not require that CLI.

## How it uses Relate

- **One file:** `data/ftc.rl` holds 296,273 reports, 248,930 numbers, 96,126 ranges and their NANPA holders, rate
  centers and 1,000-number block assignments, compacted to Parquet with `relate clone`.
- **Cypher on the embedded engine** finds the ranges, ranks holders, and runs what-ifs in a transaction that is rolled
  back.
- **WebAssembly:** the browser demo runs Relate on a smaller graph.
- **MCP:** `.mcp.json` starts Dropnet's own read-only tools (`assess_number`, `carriers`, `read_cypher`, …) and
  `relate serve --mcp` on the same file, so an agent sees the evidence and its caution before it answers. Start
  `claude` from the activated virtual environment; [setup for the desktop app](docs/EVIDENCE.md#agents-and-mcp).
- Also: full-text and optional vector `SEARCH`, Bolt and the HTTP Query API, and a `relate run dropnet-ftc` extension.
  Details in [EVIDENCE.md](docs/EVIDENCE.md).

Built for the Relate by Neo4j Hackathon. MIT license. FTC, FCC and NANPA public data. AI coding tools assisted the
implementation and documentation; the disclosure is in [EVIDENCE.md](docs/EVIDENCE.md).

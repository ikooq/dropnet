# Dropnet

![Checking 771-999-0716 in the browser demo: its range's holder and block assignee, the range graph, another range of the same holder, and the carrier table](docs/img/demo.gif)

**Scam reports arrive one at a time; the scams don't.** Most numbers in FTC complaints are reported only once, so a
list of numbers is always behind, but the six-digit number **ranges** behind them keep coming back.

**Result:** 4.3% → 14.3% of later complaints matched when flagged ranges join the number list (a simple range ranking:
14.5%, so the gain is from watching ranges, not from our ranking). What Dropnet adds is the graph: who holds each range,
and which other flagged ranges share that holder.

[![Try 771-999-0716 in the demo, no install](https://img.shields.io/badge/Try-771--999--0716-d9480f?style=for-the-badge)](https://ikooq.github.io/dropnet/#n=7719990716)
[![Video, 2 minutes](https://img.shields.io/badge/Video-2_minutes-30363d?style=for-the-badge)](VIDEO_LINK_BEFORE_SUBMITTING)
[![Every result, its method and its limits](https://img.shields.io/badge/Evidence-methods_and_limits-30363d?style=for-the-badge)](docs/EVIDENCE.md)

No install: the demo runs Relate in your browser. Or watch [range 365-826 being flagged before its numbers were reported](https://ikooq.github.io/dropnet/#early).

## What it found

92% of the 248,930 phone numbers in 296,273 FTC complaints
were reported exactly once, so a list of reported numbers is always behind. What repeats is the **range**, the first six
digits of a number. Dropnet connects the complaints, numbers, ranges and the carriers that hold those ranges in one
Relate graph, so an analyst can see the pattern and follow the evidence.

**One number.** Rules learned from complaints before Nov 2 matched **4.3%** of the 103,620 later complaints when they
listed repeat numbers, and **14.3%** when they also listed 2,872 flagged ranges. The gain comes from watching ranges,
not from a clever ranking: at the same budget, ranges picked simply by how many numbers were reported from them matched
**14.5%** and ours **14.3%**. What Dropnet adds is the graph: why a range is flagged, who holds it, and what is linked to
it.

**One case.** Dropnet flagged range `365-826` on Oct 19. Over the next 24 days, **323 numbers** from it appeared in
complaints for the first time. No list of numbers could have held them; the range was already flagged.

**Why a graph.** Each US range links to the carrier NANPA lists as its holder. One traversal shows that four of the 15
holders with the most flagged ranges hold 20 or more flagged ranges per 100 they hold, against about 1 for the three
largest wireless carriers, and that unflagged ranges of the leading holders became flagged later 3.7 times as often as
others. Matched on earlier complaints and area code, that falls to 1.22× (1.14–1.31) after matching: most of the gap was the
complaints already there. In a review queue of the first 500 ranges, 302 were flagged later when the holder broke ties,
against 270 by complaints alone.

A range or a holder is a lead for a person to check, not proof: complaints are unverified, caller ID can be faked, and
numbers can be ported. Dropnet never blocks anything.

## Judge FAQ

**Caller ID can be faked. Doesn't that break this?** It limits it, and Dropnet says so. Ranges are built only from
reports whose caller area code differs from the consumer's, since faked local numbers usually copy the consumer's own
area code; every answer carries a spoofing caution, and a holder is never called the caller.
[Who holds flagged ranges](docs/EVIDENCE.md#who-holds-flagged-ranges)

**What about legitimate callers in a flagged range?** A range covers up to 10,000 numbers, and the FTC data contain no
legitimate calls, so their share is unknown. That is why Dropnet ranks leads for a person and never blocks; a what-if
counts matching complaints, not harm avoided. [Limits](docs/EVIDENCE.md#equal-budget-comparison)

**Why not just block reported numbers?** Most reported numbers appear once, so a number list only knows yesterday's
numbers. Range `365-826` was flagged on Oct 19, and 323 numbers from it first showed up in complaints after that day.
[Evidence index](docs/EVIDENCE.md)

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
GIL, so the server waits during that first load. The page itself appears at once, later requests are fast, and the
browser demo, on a smaller graph, loads in about 2 seconds.

**What is still open?** Three things, named as next steps rather than results. The holder signal is small once
matched on earlier complaints and area code, 1.22× (1.14–1.31) after matching, and rests on one month of data. Whether
Dropnet helps analysts decide better was not measured; one blinded reviewer rated 30 ranges, and a small timed test with
non-specialists is set up in advance in [docs/study](docs/study/PROTOCOL.md), its result to be added whatever it shows.
And the effect on legitimate callers is unknown, because the FTC data hold none. [Evidence index](docs/EVIDENCE.md)

**How can I check the results myself?** `python -m dropnet ftc-eval` reprints the hold-out table, `python -m dropnet
check-claims` checks every number in these docs against it, and EVIDENCE gives the file and command behind each claim.
A forward test was frozen on Nov 23, before its data existed, and is scored on Dec 8.
[Evidence index](docs/EVIDENCE.md) · [Pre-registration](docs/prediction/README.md)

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

On Windows, if `python` opens the Microsoft Store instead of running, use the Python launcher for the first line:
`py -m venv .venv`. After activating the venv, `python` is the venv's own Python and the other lines work as written.

`serve` prints the page address at once. Open [localhost:8000](http://127.0.0.1:8000): the page appears immediately
with "Loading the graph…", and the data follow about 10 seconds later. The graph loads on that first open; Relate
opens the 89 MB file while holding Python's GIL, so the server does not respond to anything else during those seconds.
Later requests are fast. Then:

1. Type `771-999-0716` in **Check a reported number** and press **Assess**. The result shows **FRACTEL, LLC** as the
   prefix holder (OCN `965H`, 606 flagged out of 2,858 prefixes it holds) and **ONVOY, LLC** as the assignee of the
   1,000-number block. (The browser demo's button is called **Check**.)
2. In **Who holds flagged ranges**, open a carrier to see its flagged ranges, rate centers and complaint categories.
3. Click **Open range 771-999 in graph** in the number result, then choose a range under **Flagged ranges sharing OCN
   965H**. Run a what-if, or download the case as its own `.rl` file.

### Evaluation and tests

`serve` keeps its terminal busy. Run these in a second terminal with the venv activated (or stop `serve` with Ctrl+C
first):

```bash
python -m dropnet ftc-eval          # the hold-out table
python -m dropnet check-claims      # the numbers in README, EVIDENCE, the submission and the diagram match it
python -m pip install -e ".[dev]"   # required once before the tests: installs pytest
python -m pytest
```

## How it uses Relate

- **One file:** `data/ftc.rl` holds 296,273 reports, 248,930 numbers, 96,126 ranges and their NANPA holders, rate
  centers and 1,000-number block assignments, compacted to Parquet with `relate clone`.
- **Cypher on the embedded engine** finds the ranges, ranks holders, and runs what-ifs in a transaction that is rolled
  back.
- **WebAssembly:** the browser demo runs Relate on a smaller graph.
- **MCP:** `.mcp.json` starts Dropnet's own read-only tools (`assess_number`, `carriers`, `read_cypher`, …) and
  `relate serve --mcp` on the same file, so an agent sees the evidence and its caution before it answers.
  It needs the `dropnet` command on PATH: start `claude` from the activated virtual environment. In the Claude desktop
  app, which does not see the venv, add a local entry once:
  `claude mcp add --scope local dropnet -- <repo>/.venv/Scripts/python.exe -m dropnet mcp`
  (`.venv/bin/python` on macOS/Linux).
- Also: full-text and optional vector `SEARCH`, Bolt and the HTTP Query API, and a `relate run dropnet-ftc` extension.
  Details in [EVIDENCE.md](docs/EVIDENCE.md).

Built for the Relate by Neo4j Hackathon. MIT license. FTC, FCC and NANPA public data. AI coding tools assisted the
implementation and documentation; the disclosure is in [EVIDENCE.md](docs/EVIDENCE.md).

"""Check that the headline numbers in the README, EVIDENCE, the submission text and the diagram match the results.

Claims use the evaluation and replay outputs; `check(graph=True)` also recounts reports in
data/ftc.rl. A claim is a regex whose groups capture numbers in the text: each capture must equal the value computed
from the data, and the headline claims must appear in every file that is listed for them.

    python -m dropnet check-claims [--graph]
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config
from .numfmt import pct_number

FILES = {"README": "README.md", "EVIDENCE": "docs/EVIDENCE.md", "devpost": "docs/devpost.md",
         "index": "docs/index.html", "diagram": "docs/img/architecture.svg"}
WORDS = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine"}

# (name, regex, value names for its groups, files where it must appear)
CLAIMS: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = [
    ("reports", r"\b(29\d,\d{3})\b", ("reports",), ("README", "EVIDENCE", "devpost", "diagram")),
    ("numbers", r"\b(24\d,\d{3}) (?:phone )?numbers\b", ("numbers",), ("README", "devpost")),
    ("test reports", r"\b(10\d,\d{3}) (?:later )?complaints\b", ("test_reports",), ("README", "EVIDENCE", "devpost")),
    # hold-out: numbers only -> numbers + ranges
    ("hold-out (README)", r"\*\*(\d+\.\d)%\*\* of the [\d,]+ later complaints.*?\*\*(\d+\.\d)%\*\*",
     ("base", "geo"), ("README",)),
    ("hold-out (EVIDENCE)", r"Hold-out: (\d+\.\d)% → (\d+\.\d)% \((\d+\.\d)% with toll-free\)",
     ("base", "geo", "all"), ("EVIDENCE",)),
    ("hold-out (devpost table)", r"complaints filed on or after Nov 2 \| (\d+\.\d)% \| \*\*(\d+\.\d)%\*\*",
     ("base", "geo"), ("devpost",)),
    ("hold-out (diagram)", r"hold-out: (\d+\.\d) % numbers → (\d+\.\d) % with ranges", ("base", "geo"), ("diagram",)),
    # equal budget: Dropnet's ranking vs ranking by distinct numbers
    ("equal budget (EVIDENCE)", r"Dropnet (\d+\.\d\d)%, naive (\d+\.\d\d)%", ("geo2", "naive2"), ("EVIDENCE",)),
    ("equal budget (EVIDENCE table)", r"naive geographic prefixes \| [\d,]+ \| (\d+\.\d\d)%", ("naive2",),
     ("EVIDENCE",)),
    ("equal budget (devpost)", r"reported matched (\d+\.\d\d)%, against Dropnet's (\d+\.\d\d)%", ("naive2", "geo2"),
     ("devpost",)),
    ("equal budget (README)", r"matched \*\*(\d+\.\d)%\*\* and ours \*\*(\d+\.\d)%\*\*", ("naive", "geo"),
     ("README",)),
    ("equal budget (diagram)", r"naive range ranking: (\d+\.\d) %", ("naive",), ("diagram",)),
    # holders
    ("holders 20+ per 100", r"\b(One|Two|Three|Four|Five|Six|Seven|Eight|Nine|one|two|three|four|five|six|seven|"
     r"eight|nine) of the 15 (?:holders|largest holders)", ("holders_20",), ("README", "devpost")),
    ("holders (diagram)", r"holders: (\d) of top 15 at ≥20 flagged per 100", ("holders_20_int",), ("diagram",)),
    ("holder prior", r"flagged later (\d+\.\d)% (?:of the time, against|vs) (\d+\.\d)%[^(]{0,40}\((\d+\.\d)×",
     ("prior_leader", "prior_other", "prior_lift"), ("EVIDENCE", "devpost")),
    ("holder prior (prose)", r"(\d+\.\d)% of those become flagged again[^.]*?(\d+\.\d)% of the other",
     ("prior_leader", "prior_other"), ()),
    ("holder prior (README)", r"flagged later (\d+\.\d) times as often", ("prior_lift",), ("README",)),
    ("holder prior (diagram)", r"holder signal: (\d+\.\d)× crude", ("prior_lift",), ("diagram",)),
    # the same holder signal after matching on earlier complaint counts, number counts and geography
    ("holder matched", r"(\d+\.\d\d)× \((\d+\.\d\d)–(\d+\.\d\d)\) after matching", ("adj", "adj_lo", "adj_hi"),
     ("README", "EVIDENCE", "devpost")),
    ("holder matched (diagram)", r"→ (\d+\.\d\d)× matched", ("adj",), ("diagram",)),
    ("holder review queue", r"first 500 ranges, (\d+) were flagged later when the holder broke ties, against (\d+) by "
     r"complaints alone", ("q500_with", "q500_without"), ()),
    ("weekly review queue", r"\*\*([\d,]+) later flags vs\. ([\d,]+)\*\* with complaints alone",
     ("replay500_with", "replay500_without"), ("README", "devpost")),
    ("weekly review changes", r"weekly changes were ([-−+\d, ]+ and [-−+\d]+)\.",
     ("replay500_changes",), ("README", "devpost")),
    ("weekly review queue tie", r"At 1,000 places per week, both queues yielded ([\d,]+)\.",
     ("replay1000_tie",), ("README", "devpost")),
    ("headline (README)", r"\*\*Result:\*\* (\d+\.\d)% → (\d+\.\d)% of later complaints.{0,80}?a simple range ranking: "
     r"\s*(\d+\.\d)%", ("base", "geo", "naive"), ("README",)),
    ("headline (devpost)", r"matched (\d+\.\d)% with repeat numbers alone and (\d+\.\d)% with flagged ranges added\. "
     r"A simple range ranking matched slightly more \((\d+\.\d)%\)", ("base", "geo", "naive"), ("devpost",)),
    # FCC
    ("FCC", r"\b(\d+) of (?:the )?(\d+) (?:largest|top) ranges", ("fcc_confirmed", "fcc_checked"),
     ("EVIDENCE", "diagram")),
    # the same check against unflagged ranges with the same complaint and number counts (fcc_crosscheck_matched)
    ("FCC matched", r"(\d+\.\d\d)× as often \((\d+\.\d\d)–(\d+\.\d\d); ([\d,]+) of ([\d,]+) flagged ranges",
     ("fcc_m", "fcc_m_lo", "fcc_m_hi", "fcc_m_compared", "fcc_m_flagged"), ("EVIDENCE", "devpost")),
    ("FCC matched (diagram)", r"top ranges; matched (\d+\.\d\d)×", ("fcc_m",), ("diagram",)),
]


def pct(x: float, digits: int = 1) -> str:
    return pct_number(x, digits)


def replay_values(replay: dict) -> dict[str, str]:
    weeks = [{row["reviewed"]: row for row in week["budgets"]} for week in replay["windows"]]
    with_holder = sum(week[500]["with_holder"] for week in weeks)
    without_holder = sum(week[500]["complaints_only"] for week in weeks)
    changes = [week[500]["with_holder"] - week[500]["complaints_only"] for week in weeks]
    deltas = [f"{n:+d}".replace("-", "−") if n else "0" for n in changes]
    large_with = sum(week[1000]["with_holder"] for week in weeks)
    large_without = sum(week[1000]["complaints_only"] for week in weeks)
    return {"replay500_with": f"{with_holder:,}", "replay500_without": f"{without_holder:,}",
            "replay500_changes": ", ".join(deltas[:-1]) + " and " + deltas[-1],
            "replay1000_tie": f"{large_with:,}" if large_with == large_without else "queues differ"}


def expected(ev: dict) -> dict[str, str]:
    cp, carriers = ev["carrier_prior"], ev["carriers"]
    n20 = sum(1 for c in carriers[:15] if c["flagged_per_100_ranges"] >= 20)
    return {
        "reports": f"{ev['stats']['reports']:,}", "numbers": f"{ev['stats']['numbers']:,}",
        "test_reports": f"{ev['test_reports']:,}",
        "base": pct(ev["baseline"]["coverage"]), "geo": pct(ev["dropnet_geographic"]["coverage"]),
        "all": pct(ev["dropnet"]["coverage"]),
        "geo2": pct(ev["dropnet_geographic"]["coverage"], 2), "naive2": pct(ev["naive_geographic"]["coverage"], 2),
        "naive": pct(ev["naive_geographic"]["coverage"]),
        "holders_20": WORDS[n20], "holders_20_int": str(n20),
        "prior_leader": pct(cp["leader_flagged_later"]), "prior_other": pct(cp["other_flagged_later"]),
        "prior_lift": f"{cp['lift']:.1f}",
        "fcc_confirmed": str(ev["fcc_crosscheck"]["pools_confirmed"]),
        "fcc_checked": str(ev["fcc_crosscheck"]["pools_checked"]),
        **adjusted_values(ev),
        **fcc_matched_values(ev),
    }


def fcc_matched_values(ev: dict) -> dict[str, str]:
    m = ev.get("fcc_crosscheck_matched")
    if not m:
        return {}
    return {"fcc_m": f"{m['matched_ratio']:.2f}", "fcc_m_lo": f"{m['matched_ratio_ci95'][0]:.2f}",
            "fcc_m_hi": f"{m['matched_ratio_ci95'][1]:.2f}", "fcc_m_compared": f"{m['flagged_compared']:,}",
            "fcc_m_flagged": f"{m['flagged_ranges']:,}"}


def adjusted_values(ev: dict) -> dict[str, str]:
    x = ev.get("carrier_prior_adjusted")
    if not x:
        return {}
    q500 = next(q for q in x["budget"] if q["reviewed"] == 500)
    return {"adj": f"{x['adjusted_lift']:.2f}", "adj_lo": f"{x['adjusted_lift_ci95'][0]:.2f}",
            "adj_hi": f"{x['adjusted_lift_ci95'][1]:.2f}",
            "q500_with": str(q500["flagged_later_with_holder_tiebreak"]),
            "q500_without": str(q500["flagged_later_by_complaints_only"])}


# rows of the `ftc-eval` table, in print order, and the result each row prints
CLI_ROWS = ("blocklist_all_seen", "baseline", "dropnet_geographic", "naive_geographic", "dropnet")


def cli_vs_browser(ev: dict, demo: dict) -> list[str]:
    """`python -m dropnet ftc-eval` must print the shares the browser shows from docs/data/graph.json."""
    import contextlib
    import io
    from .cli_live import _print_eval
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        _print_eval(ev)
    printed = re.findall(r"^\|[^|\n]+\|[^|\n]+\| (\d+\.\d)% \|$", out.getvalue(), re.M)
    if len(printed) != len(CLI_ROWS):
        return [f"ftc-eval printed {len(printed)} share rows, expected {len(CLI_ROWS)}"]
    problems = []
    for part, cli in zip(CLI_ROWS, printed):
        browser = pct(demo["eval"][part]["coverage"])  # what the page's toFixed(1) shows
        if cli != browser:
            problems.append(f"ftc-eval prints {cli}% for {part}; the browser shows {browser}%")
    return problems


PREDICTION = Path("docs") / "prediction"
FROZEN = (("numbers", "numbers.txt"), ("ranges", "ranges.txt"), ("seen_numbers", "seen_numbers.txt.gz"))
# How README, EVIDENCE and devpost state the result once it exists (docs/prediction/RUNBOOK.md, step 4)
FORWARD = re.compile(r"Pre-registered forward test \(result\): (\d+\.\d)% → (\d+\.\d)% \((\d+\.\d+)×\)")


def prediction_problems(root: Path, texts: dict[str, str]) -> list[str]:
    """The frozen lists must match their manifest hashes. Once result-<day>.json is published it must be a complete
    run, and README, EVIDENCE and devpost must state its numbers in the RUNBOOK's sentence."""
    import hashlib
    pred = root / PREDICTION
    manifest = json.loads((pred / "manifest.json").read_text(encoding="utf-8"))
    problems = []
    for name, file in FROZEN:
        path = pred / file
        if not path.exists():
            problems.append(f"{PREDICTION.as_posix()}/{file}: missing")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != manifest["frozen"][f"{name}_sha256"]:
            problems.append(f"{PREDICTION.as_posix()}/{file}: changed since it was frozen (manifest.json hash)")
    app = (root / "docs/app.js").read_text(encoding="utf-8")
    published = [path for path in sorted(pred.glob("result-*.json"))
                 if json.loads(path.read_text(encoding="utf-8")).get("complete")]
    expected_pointer = 'const PUBLISHED_PREDICTION_RESULT = "prediction/result-2026-12-08.json?v='
    if published:
        if expected_pointer not in app:
            problems.append("docs/app.js: published forward result is not enabled in the browser")
        index = (root / "docs/index.html").read_text(encoding="utf-8")
        version = re.search(r'src="app\.js\?v=(\d+)"', index)
        if not version or int(version[1]) < 42:
            problems.append("docs/index.html: app.js cache version was not raised for the forward result")
    elif "const PUBLISHED_PREDICTION_RESULT = null;" not in app:
        problems.append("docs/app.js: forward result URL is enabled without a published result")
    for result_file in sorted(pred.glob("result-*.json")):
        result = json.loads(result_file.read_text(encoding="utf-8"))
        where = f"{PREDICTION.as_posix()}/{result_file.name}"
        if not result.get("complete"):
            problems.append(f"{where}: a dry run is published as the result")
            continue
        hashes = result.get("test_files_sha256")
        if not isinstance(hashes, dict) or not hashes:
            problems.append(f"{where}: missing test-file SHA-256 hashes")
        else:
            for name, digest in hashes.items():
                path = root / "data/ftc/after-freeze" / name
                if not path.is_file():
                    problems.append(f"{where}: missing archived FTC file {name}")
                    continue
                import gzip
                try:
                    actual = hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest()
                except (OSError, EOFError):
                    actual = None
                if actual != digest:
                    problems.append(f"{where}: FTC file hash differs for {name}")
        snapshot = root / "data/ftc/after-freeze/source-snapshot.json"
        if not snapshot.is_file():
            problems.append(f"{where}: missing FTC source snapshot")
        else:
            source = json.loads(snapshot.read_text(encoding="utf-8"))
            if source.get("file_sha256") != hashes:
                problems.append(f"{where}: source snapshot hashes differ")
            expected = sorted(name for name in source.get("index_files", [])
                              if manifest["training"]["last_file"] <
                              name.removeprefix("DNC_Complaint_Numbers_")[:10] <= result.get("available_on", ""))
            if source.get("selected_files") != expected or result.get("test_files") != expected:
                problems.append(f"{where}: source index and scored files differ")
            try:
                captured = datetime.fromisoformat(source["captured_at"])
                if captured.tzinfo is None or captured.astimezone(timezone(timedelta(hours=-5))).date().isoformat() <= result["available_on"]:
                    raise ValueError("source capture precedes cutoff")
            except (KeyError, TypeError, ValueError):
                problems.append(f"{where}: source snapshot was not captured after the cutoff")
        verdicts = result.get("hypotheses", [])
        if {h.get("id") for h in verdicts} != {"H1", "H2", "H3"} or any(
                not isinstance(h.get("passed"), bool) for h in verdicts):
            problems.append(f"{where}: missing or unevaluable hypothesis verdict")
        f = result["filed_after_freeze"]
        want = (pct(f["shares"]["numbers_only"]), pct(f["shares"]["numbers_and_geographic_ranges"]),
                f"{f['lift_geographic']}")
        for key in ("README", "EVIDENCE", "devpost"):
            found = [m.groups() for m in FORWARD.finditer(texts[key].replace("\n", " "))]
            if not found:
                problems.append(f"{FILES[key]}: missing the forward-test result sentence")
            problems += [f"{FILES[key]}: forward test says {g}, {where} says {want}" for g in found if g != want]
    return problems


# Outcomes Dropnet never measured. The texts may say what a rule matches or excludes, not that it protects anyone.
BANNED = re.compile(r"\b(protects|prevents|stops fraud|blocks scams)\b", re.I)
BANNED_IN = ("README", "EVIDENCE", "devpost")


def unmeasured_words(texts: dict[str, str]) -> list[str]:
    return [f"{FILES[key]}:{texts[key].count(chr(10), 0, m.start()) + 1}: unmeasured claim '{m[0]}'"
            for key in BANNED_IN for m in BANNED.finditer(texts[key])]


# Must be replaced before the submission: `check-claims --submission` fails while any remains
PLACEHOLDERS = ("VIDEO_LINK_BEFORE_SUBMITTING",)


def placeholders(texts: dict[str, str]) -> list[str]:
    return [f"{FILES[key]}:{text.count(chr(10), 0, text.index(ph)) + 1}: placeholder {ph} not replaced"
            for key, text in texts.items() for ph in PLACEHOLDERS if ph in text]


FLAG_QUOTE = re.compile(r'for (\d{3})-(\d{3}), "Flagged on ([A-Z][a-z]{2} \d{1,2}); (\d+) of (\d+) numbers')
SLICE_QUOTE = re.compile(r"OCN (\w+): (\d+) of ([\d,]+) shown \(the demo holds (\d+) of ([\d,]+) flagged ranges\)")


def demo_quotes(texts: dict[str, str], demo: dict) -> list[str]:
    """Lines quoted from the public demo must say what the demo's data would make it say."""
    from datetime import date
    pools = {p["id"][5:]: p for p in demo["pools"]}
    problems, seen = [], set()
    for key in LINKED:
        text = texts[key].replace("\n", " ")
        for m in FLAG_QUOTE.finditer(text):
            seen.add(("flag", key))
            p = pools.get(m[1] + m[2], {})
            d = date.fromisoformat(p["flag_day"]) if p.get("flag_day") else None
            want = (f"{d:%b} {d.day}" if d else None, str(p.get("numbers_first_seen_after_flag")),
                    str(p.get("all_numbers")))
            if (m[3], m[4], m[5]) != want:
                problems.append(f"{FILES[key]}: demo flag line for {m[1]}-{m[2]} says {m.groups()[2:]}, the demo "
                                f"data say {want}")
        for m in SLICE_QUOTE.finditer(text):
            seen.add(("slice", key))
            n = demo["numbering"]
            want = (str(sum(1 for h in n["holders"] if h["ocn"] == m[1])),
                    f"{n['flagged_totals_by_ocn'].get(m[1], 0):,}", str(len(demo["pools"])),
                    f"{demo['summary']['campaigns']['pool']:,}")
            if m.groups()[1:] != want:
                problems.append(f"{FILES[key]}: demo holder line for OCN {m[1]} says {m.groups()[1:]}, the demo "
                                f"data say {want}")
    problems += [f"docs/devpost.md: missing the demo's {kind} line" for kind in ("flag", "slice")
                 if (kind, "devpost") not in seen]
    return problems


LINKED = ("README", "EVIDENCE", "devpost")
TARGET = re.compile(r"\]\(([^)\s]+)\)")          # every markdown link or image target: ](target)
COMMENT = re.compile(r"<!--.*?-->", re.S)
LOCAL_HOSTS = ("127.0.0.1", "localhost")


def _anchors(markdown: str) -> set[str]:
    """GitHub's heading anchors: lower case, punctuation dropped, spaces to hyphens."""
    out = set()
    for line in markdown.splitlines():
        if m := re.match(r"#{1,6}\s+(.*)", line):
            out.add(re.sub(r"[^\w\- ]", "", m[1].strip().lower()).replace(" ", "-"))
    return out


def _fetch_status(url: str, timeout: float = 15) -> int | str:
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "dropnet-check-claims"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:  # noqa: BLE001 - DNS, timeout, TLS: report it as the reason
        return type(e).__name__


def link_problems(root: Path, texts: dict[str, str], online: bool, fetch=_fetch_status) -> list[str]:
    """Every link in README, EVIDENCE and devpost: local files and #anchors offline; web pages only when `online`
    (each URL once; links to a local server are skipped). Links inside HTML comments are not links."""
    problems, seen = [], {}
    for key in LINKED:
        path = root / FILES[key]
        text = COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), texts[key])  # keep line numbers
        for m in TARGET.finditer(text):
            target, line = m[1], text.count("\n", 0, m.start()) + 1
            where = f"{FILES[key]}:{line}"
            if target.startswith("mailto:"):
                continue
            if target.startswith(("http://", "https://")):
                if not online or any(h in target.split("/")[2] for h in LOCAL_HOSTS):
                    continue
                url = target.split("#")[0]
                if url not in seen:
                    seen[url] = fetch(url)
                if seen[url] != 200:
                    problems.append(f"{where}: {target} answered {seen[url]}")
                continue
            file_part, _, anchor = target.partition("#")
            dest = (path.parent / file_part).resolve() if file_part else path
            if not dest.exists():
                problems.append(f"{where}: {target} does not exist")
            elif anchor and dest.suffix == ".md" and anchor.lower() not in _anchors(dest.read_text(encoding="utf-8")):
                problems.append(f"{where}: {target} has no heading #{anchor}")
    return problems


def check(root: Path | str = config.ROOT, graph: bool = False, submission: bool = False,
          links: bool | None = None) -> list[str]:
    """Return a list of problems; empty means every claim matches the data."""
    root = Path(root)
    ev = json.loads((root / "data" / "ftc" / "eval.json").read_text(encoding="utf-8"))
    replay = json.loads((root / "docs" / "triage" / "results.json").read_text(encoding="utf-8"))
    want = {**expected(ev), **replay_values(replay)}
    texts = {k: (root / f).read_text(encoding="utf-8") for k, f in FILES.items()}
    problems = []
    for name, rx, groups, required in CLAIMS:
        pattern = re.compile(rx, re.S)
        for key, text in texts.items():
            hits = list(pattern.finditer(text.replace("\n", " ")))  # same offsets; wrapped lines still match
            if key in required and not hits:
                problems.append(f"{FILES[key]}: missing '{name}'")
            for m in hits:
                for g, value in zip(groups, m.groups()):
                    if value.capitalize() != want[g].capitalize():
                        line = text.count("\n", 0, m.start()) + 1
                        problems.append(f"{FILES[key]}:{line}: '{name}' says {value}, data says {want[g]}")
    # the browser demo reads its own copies of the results
    demo = json.loads((root / "docs" / "data" / "graph.json").read_text(encoding="utf-8"))
    if demo["summary"]["reports"] != ev["stats"]["reports"]:
        problems.append(f"docs/data/graph.json: {demo['summary']['reports']} reports, eval.json "
                        f"{ev['stats']['reports']}")
    for part in ("baseline", "dropnet_geographic", "naive_geographic", "dropnet"):
        if demo["eval"].get(part, {}).get("coverage") != ev[part]["coverage"]:
            problems.append(f"docs/data/graph.json: eval.{part}.coverage differs from data/ftc/eval.json")
    problems += cli_vs_browser(ev, demo)
    problems += demo_quotes(texts, demo)
    # EVIDENCE's holder table, one row per start day and number of leaders
    splits = {(s["split_day"], str(s["top"])): (pct(s["leader_flagged_later"]), pct(s["other_flagged_later"]),
                                                 f"{s['lift']:.1f}") for s in ev.get("carrier_prior_splits", [])}
    rows_seen = 0
    for m in re.finditer(r"^\| (2026-\d\d-\d\d) \| (\d+) \| (\d+\.\d)% \| (\d+\.\d)% \| (\d+\.\d)× \|$",
                         texts["EVIDENCE"], re.M):
        rows_seen += 1
        want_row = splits.get((m[1], m[2]))
        if want_row != (m[3], m[4], m[5]):
            line = texts["EVIDENCE"].count("\n", 0, m.start()) + 1
            problems.append(f"docs/EVIDENCE.md:{line}: holder split {m[1]}/{m[2]} says {m[3]}%, {m[4]}%, {m[5]}×; "
                            f"data says {want_row}")
    if rows_seen != len(splits):
        problems.append(f"docs/EVIDENCE.md: holder table has {rows_seen} rows, eval.json {len(splits)} splits")
    # EVIDENCE's matched holder table, one row per start day
    adjusted = {s["split_day"]: (f"{s['crude_lift_in_compared']:.2f}", f"{s['adjusted_lift']:.2f}",
                                 f"{s['adjusted_lift_ci95'][0]:.2f}", f"{s['adjusted_lift_ci95'][1]:.2f}",
                                 f"{s['compared_ranges']:,}", f"{s['open_ranges']:,}")
                for s in ev.get("carrier_prior_adjusted", {}).get("splits", [])}
    seen_adjusted = 0
    for m in re.finditer(r"^\| (2026-\d\d-\d\d) \| (\d+\.\d\d)× \| (\d+\.\d\d)× \| (\d+\.\d\d)–(\d+\.\d\d) \| "
                         r"([\d,]+) of ([\d,]+) \|$", texts["EVIDENCE"], re.M):
        seen_adjusted += 1
        if adjusted.get(m[1]) != m.groups()[1:]:
            line = texts["EVIDENCE"].count("\n", 0, m.start()) + 1
            problems.append(f"docs/EVIDENCE.md:{line}: matched holder row {m[1]} says {m.groups()[1:]}; "
                            f"data says {adjusted.get(m[1])}")
    if seen_adjusted != len(adjusted):
        problems.append(f"docs/EVIDENCE.md: matched holder table has {seen_adjusted} rows, "
                        f"eval.json {len(adjusted)} splits")
    demo_carriers = json.loads((root / "docs" / "data" / "carriers.json").read_text(encoding="utf-8"))["carriers"]
    if demo_carriers[:15] != ev["carriers"][:15]:
        problems.append("docs/data/carriers.json: top 15 holders differ from data/ftc/eval.json")
    problems += prediction_problems(root, texts)
    problems += unmeasured_words(texts)
    if submission:
        problems += placeholders(texts)
    if submission if links is None else links:  # links before submitting: local files, anchors and web pages
        problems += link_problems(root, texts, online=submission)
    if graph:
        from . import store
        conn = store.open_store(root / "data" / "ftc.rl", read_only=True)
        try:
            n = store.rows(conn, "MATCH (r:Report) RETURN count(r) AS n")[0]["n"]
        finally:
            conn.close()
        if n != ev["stats"]["reports"]:
            problems.append(f"data/ftc.rl: {n:,} reports, eval.json {ev['stats']['reports']:,}")
    return problems


def main(graph: bool = False, submission: bool = False) -> int:
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    problems = check(graph=graph, submission=submission)
    for p in problems:
        print(p)
    print("claims: OK" if not problems else f"claims: {len(problems)} problem(s)")
    if not submission and (pending := placeholders(
            {k: (config.ROOT / f).read_text(encoding="utf-8") for k, f in FILES.items()})):
        print(f"note: {len(pending)} placeholder(s) to replace before submitting; "
              "`check-claims --submission` fails until they are")
    return 1 if problems else 0

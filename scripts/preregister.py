"""Pre-registered forward test of Dropnet's range rule.

freeze: learn the number list and the ranges from every FTC file published so far and write them, with hashes,
        to docs/prediction/. The git commit that adds them is the timestamp.
check:  score those frozen lists, unchanged, on FTC files dated after the last training file.

    python scripts/preregister.py freeze --out docs/prediction data/ftc/raw data/ftc/fresh-2026-11-18 data/ftc/fresh-2026-11-23
    python scripts/preregister.py check --prediction docs/prediction --test-dir data/ftc/after-freeze --out-dir docs/prediction

check scores only files dated after the last training file and up to AVAILABLE_ON, the date fixed in
docs/prediction/README.md. Until that date has closed in US Eastern time and a
verified FTC source snapshot exists, it refuses to write into docs/prediction.
"""
import argparse
import gzip
import hashlib
import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dropnet.ftc.parse import TOLL_FREE, read_reports
from dropnet.ftc.fetch import INDEX_URL, capture_snapshot, csv_links
from dropnet.ftc.robustness import _numbers, pools

MIN_NUMBERS = 5   # a range needs at least 5 distinct reported numbers, the same rule as every earlier test
MIN_REPORTS = 2   # the baseline blocks numbers reported at least twice
AVAILABLE_ON = "2026-12-08"  # test set: files dated after the last training file, available on this day
# The hypotheses as written in docs/prediction/README.md before the data existed. The site (docs/app.js) applies the
# same thresholds to the same published fields, so the two cannot disagree.
HYPOTHESES = [
    ("H1", "Numbers + geographic ranges match at least 2x the complaints that numbers alone match", 2.0),
    ("H2", "The same holds on the call-date subset", 2.0),
    ("H3", "Of complaints about numbers never seen in training, at least 10% fall in a frozen geographic range", 0.10),
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _file_day(path: Path) -> str:
    return path.name.split("_")[-1][:10]


def _short_day(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d:%b} {d.day}"


def _reports(paths):
    seen, out = set(), []
    for r in read_reports(paths):
        if r.id not in seen:
            seen.add(r.id)
            out.append(r)
    return out


def freeze(dirs: list[Path], out: Path) -> dict:
    paths = sorted((p for d in dirs for p in d.glob("*.csv.gz")), key=_file_day)
    if len({p.name for p in paths}) != len(paths):
        raise SystemExit("The same FTC file appears in two folders")
    reports = _reports(paths)
    obs = [(r.number, r.number[:6], r.created_day, r.neighbor) for r in reports]
    numbers = _numbers(obs, MIN_REPORTS)
    blocks = pools(obs, MIN_NUMBERS)
    out.mkdir(parents=True, exist_ok=True)
    (out / "numbers.txt").write_text("".join(n + "\n" for n in sorted(numbers)), encoding="utf-8", newline="\n")
    (out / "ranges.txt").write_text(
        "".join(f"{b}\t{'toll-free' if b[:3] in TOLL_FREE else 'geographic'}\n" for b in sorted(blocks)),
        encoding="utf-8", newline="\n")
    seen = "".join(n + "\n" for n in sorted({r.number for r in reports})).encode()
    (out / "seen_numbers.txt.gz").write_bytes(gzip.compress(seen, mtime=0))
    manifest = {
        "frozen_on": date.today().isoformat(),
        "rule": {"min_distinct_numbers_per_range": MIN_NUMBERS, "baseline_min_reports_per_number": MIN_REPORTS,
                 "ranges_built_from": "reports whose caller area code differs from the consumer's"},
        "training": {"files": len(paths), "first_file": _file_day(paths[0]), "last_file": _file_day(paths[-1]),
                     "reports": len(reports), "last_filing_day": max(r.created_day for r in reports),
                     "distinct_numbers": len({r.number for r in reports})},
        "frozen": {"numbers": len(numbers), "ranges": len(blocks),
                   "geographic_ranges": sum(b[:3] not in TOLL_FREE for b in blocks),
                   "numbers_sha256": _sha(out / "numbers.txt"), "ranges_sha256": _sha(out / "ranges.txt"),
                   "seen_numbers_sha256": _sha(out / "seen_numbers.txt.gz")},
        "training_files_sha256": {p.name: hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest() for p in paths},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def frozen_problems(pred: Path) -> list[str]:
    """Files in the prediction folder whose SHA-256 no longer matches manifest.json."""
    m = json.loads((pred / "manifest.json").read_text(encoding="utf-8"))
    problems = []
    for name, file in (("numbers", "numbers.txt"), ("ranges", "ranges.txt"), ("seen_numbers", "seen_numbers.txt.gz")):
        path = pred / file
        if not path.exists():
            problems.append(f"{file} is missing")
        elif _sha(path) != m["frozen"][f"{name}_sha256"]:
            problems.append(f"{file} changed since it was frozen")
    return problems


def _load(pred: Path):
    m = json.loads((pred / "manifest.json").read_text(encoding="utf-8"))
    if problems := frozen_problems(pred):
        raise SystemExit("; ".join(problems))
    numbers = set((pred / "numbers.txt").read_text(encoding="utf-8").split())
    seen = set(gzip.decompress((pred / "seen_numbers.txt.gz").read_bytes()).decode().split())
    rows = [line.split("\t") for line in (pred / "ranges.txt").read_text(encoding="utf-8").splitlines()]
    return m, numbers, {b for b, _ in rows}, {b for b, kind in rows if kind == "geographic"}, seen


def score(records, numbers, geo, every, known_numbers=frozenset()):
    def hit(r, blocks):
        return r.number in numbers or r.number[:6] in blocks
    total = len(records)
    hits = {"numbers_only": sum(hit(r, set()) for r in records),
            "numbers_and_geographic_ranges": sum(hit(r, geo) for r in records),
            "numbers_and_all_ranges": sum(hit(r, every) for r in records)}
    unseen = [r for r in records if r.number not in known_numbers]
    return {"complaints": total, "hits": hits,
            "shares": {k: round(v / total, 4) if total else None for k, v in hits.items()},
            "lift_geographic": round(hits["numbers_and_geographic_ranges"] / hits["numbers_only"], 4)
            if hits["numbers_only"] else None,
            "never_seen_numbers": {"complaints": len(unseen),
                                   "in_a_frozen_geographic_range": sum(r.number[:6] in geo for r in unseen)}}


def hypotheses(filed: dict, called: dict) -> list[dict]:
    """Compare exact counts with registered thresholds; round only displayed values."""
    unseen = filed["never_seen_numbers"]
    values = [s["hits"]["numbers_and_geographic_ranges"] / s["hits"]["numbers_only"]
              if s["hits"]["numbers_only"] else None for s in (filed, called)] + [
              unseen["in_a_frozen_geographic_range"] / unseen["complaints"] if unseen["complaints"] else None]
    passed = [None if s["hits"]["numbers_only"] == 0 else
              s["hits"]["numbers_and_geographic_ranges"] >= 2 * s["hits"]["numbers_only"]
              for s in (filed, called)]
    passed.append(None if not unseen["complaints"] else
                  10 * unseen["in_a_frozen_geographic_range"] >= unseen["complaints"])
    return [{"id": h, "hypothesis": text, "threshold": t, "value": None if v is None else round(v, 4),
              "passed": verdict} for (h, text, t), v, verdict in zip(HYPOTHESES, values, passed)]


def _snapshot_hashes(test_dir: Path, paths: list[Path], last_file: str) -> tuple[bool, dict[str, str]]:
    """Verify local files against an independently captured FTC index snapshot."""
    hashes = {p.name: hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest() for p in paths}
    source = test_dir / "source-snapshot.json"
    if not source.exists():
        return False, hashes
    snapshot = json.loads(source.read_text(encoding="utf-8"))
    if snapshot.get("index_url") != INDEX_URL:
        raise SystemExit("FTC source snapshot has an unexpected index URL")
    archive = test_dir / "source-index.html.gz"
    if snapshot.get("index_archive") != archive.name or not archive.is_file():
        raise SystemExit("FTC source snapshot is missing its archived index page")
    try:
        index_html = gzip.decompress(archive.read_bytes()).decode("utf-8")
    except (OSError, EOFError, UnicodeError) as exc:
        raise SystemExit("FTC source index archive is invalid") from exc
    if hashlib.sha256(index_html.encode("utf-8")).hexdigest() != snapshot.get("index_sha256"):
        raise SystemExit("FTC source index hash mismatch")
    indexed = snapshot.get("index_files", [])
    if indexed != [url.rsplit("/", 1)[1] + ".gz" for url in csv_links(index_html)]:
        raise SystemExit("FTC source snapshot inventory differs from its archived index")
    expected = sorted(name for name in indexed if last_file < _file_day(Path(name)) <= AVAILABLE_ON)
    if last_file == "2026-11-19":
        weekdays = []
        day = date.fromisoformat(last_file) + timedelta(days=1)
        while day <= date.fromisoformat(AVAILABLE_ON):
            if day.weekday() < 5:
                weekdays.append(f"DNC_Complaint_Numbers_{day.isoformat()}.csv.gz")
            day += timedelta(days=1)
        if expected != weekdays:
            raise SystemExit("FTC source index is missing an expected weekday file; review publication gaps")
    if expected != [p.name for p in paths] or snapshot.get("selected_files") != expected:
        raise SystemExit("FTC source snapshot and selected local files differ")
    if snapshot.get("file_sha256") != hashes:
        raise SystemExit("FTC source snapshot hash mismatch; refresh and review the source files")
    try:
        captured = datetime.fromisoformat(snapshot["captured_at"])
        if captured.tzinfo is None:
            raise ValueError("timezone missing")
    except (KeyError, TypeError, ValueError) as exc:
        raise SystemExit("FTC source snapshot has an invalid capture time") from exc
    return captured.astimezone(timezone(timedelta(hours=-5))).date().isoformat() > AVAILABLE_ON, hashes


def _evaluate(frozen, test_dir: Path, today: str | None = None):
    m, numbers, every, geo, known = frozen
    last_file, last_day = m["training"]["last_file"], m["training"]["last_filing_day"]
    # The fixed Dec 8 cutoff falls in Eastern Standard Time (UTC-5).
    # A fixed offset keeps the release gate working on Windows without tzdata.
    today = today or datetime.now(timezone(timedelta(hours=-5))).date().isoformat()
    paths = sorted((p for p in test_dir.glob("*.csv.gz") if last_file < _file_day(p) <= AVAILABLE_ON), key=_file_day)
    if not paths:
        raise SystemExit(f"No FTC files dated after {last_file} and up to {AVAILABLE_ON} in {test_dir}")
    source_ready, test_hashes = _snapshot_hashes(test_dir, paths, last_file)
    reports, seen_ids = [], set()
    for path in paths:
        file_day = _file_day(path)
        for r in _reports([path]):
            if r.id in seen_ids:
                continue
            seen_ids.add(r.id)
            try:
                created = date.fromisoformat(r.created_day)
            except ValueError as exc:
                raise SystemExit(f"Invalid filing date in {path.name}: {r.created_day}") from exc
            if created.isoformat() > file_day or created.isoformat() > AVAILABLE_ON:
                raise SystemExit(f"Future filing date in {path.name}: {r.created_day}; review the source before scoring")
            reports.append(r)
    later = [r for r in reports if r.created_day > last_day]
    calls = []
    for r in later:
        try:
            filed, called = date.fromisoformat(r.created_day), date.fromisoformat(r.violation_day)
        except ValueError:
            continue
        if called.isoformat() > last_day and called <= filed:
            calls.append(r)
    # Secondary, not pre-registered: only complaints filed after the day the lists were frozen and published.
    strict = [r for r in later if r.created_day > m["frozen_on"]]
    # The keys filed_after_freeze / called_after_freeze are read by the site and keep their names; despite them,
    # they hold the pre-registered set: complaints filed (or called) after the training cutoff, last_filing_day.
    cohorts = {"filed_after_freeze": later, "called_after_freeze": calls, "filed_after_freeze_date": strict}
    scores = {key: score(records, numbers, geo, every, known) for key, records in cohorts.items()}
    result = {"prediction_frozen_on": m["frozen_on"], "training_cutoff": last_day,
            "available_on": AVAILABLE_ON, "checked_on": today,
            "complete": today > AVAILABLE_ON and source_ready,
            "source_snapshot": "source-snapshot.json" if source_ready else None,
            "test_files": [p.name for p in paths],
            "test_filing_days": dict(sorted(Counter(r.created_day for r in later).items())),
            **scores,
            "cohorts": {"filed_after_freeze": f"filed after the training cutoff ({last_day}); pre-registered",
                        "called_after_freeze": f"called and filed after the training cutoff ({last_day}); "
                                               "pre-registered",
                        "filed_after_freeze_date": f"filed after the freeze ({m['frozen_on']}); secondary, "
                                                   "not used for the hypotheses"},
            "hypotheses": hypotheses(scores["filed_after_freeze"], scores["called_after_freeze"]),
            "test_files_sha256": test_hashes}
    return result, cohorts


def check(pred: Path, test_dir: Path, today: str | None = None) -> dict:
    result, _ = _evaluate(_load(pred), test_dir, today)
    return result


def report(result: dict) -> str:
    """A short Markdown report, written the same way whether the hypotheses pass or fail."""
    f, c = result["filed_after_freeze"], result["called_after_freeze"]

    def pct(score, key):
        total = score["complaints"]
        return f"{score['hits'][key] / total:.1%}" if total else "n/a"

    first, last = _file_day(Path(result["test_files"][0])), _file_day(Path(result["test_files"][-1]))
    lines = ["# Pre-registered forward test: result", ""]
    if not result["complete"]:
        lines += [f"**Dry run, not the pre-registered result:** checked on {result['checked_on']}; "
                  "the cutoff has not closed in US Eastern time or the FTC source snapshot is not verified.", ""]
    lines += [f"Lists frozen on {result['prediction_frozen_on']}, scored unchanged on {len(result['test_files'])} FTC "
              f"daily files ({first} to {last}).", "",
              "| Complaints | Count | Numbers only | Numbers + geographic ranges | Lift |", "|---|---:|---:|---:|---:|"]
    cutoff, frozen = _short_day(result["training_cutoff"]), _short_day(result["prediction_frozen_on"])
    rows = [(f"Filed after the training cutoff ({cutoff})", f),
            (f"Called and filed after the training cutoff ({cutoff})", c),
            (f"Filed after the freeze ({frozen}), secondary", result["filed_after_freeze_date"])]
    for label, s in rows:
        lines.append(f"| {label} | {s['complaints']:,} | {pct(s, 'numbers_only')} | "
                     f"{pct(s, 'numbers_and_geographic_ranges')} | "
                     f"{'n/a' if s['lift_geographic'] is None else str(s['lift_geographic']) + '×'} |")
    lines += ["", f"The hypotheses are scored on the first two rows, the set fixed in advance: complaints filed after "
              f"the last training day ({cutoff}), some of them before the lists were frozen on {frozen}. The call-date "
              f"subset requires a valid call date after {cutoff} and on or before its filing date. The third row "
              f"keeps only complaints filed after the freeze; it is reported for transparency and does not change "
              f"any verdict."]
    lines += ["", "| Hypothesis | Threshold | Value | Result |", "|---|---:|---:|---|"]
    for h in result["hypotheses"]:
        verdict = "not evaluable" if h["passed"] is None else ("passed" if h["passed"] else "failed")
        lines.append(f"| {h['id']}: {h['hypothesis']} | {h['threshold']} | {h['value']} | {verdict} |")
    lines += ["", "Complaint matches, not calls blocked or fraud proven. The result is published whatever it is."]
    return "\n".join(lines) + "\n"


def write_outputs(result: dict, out_dir: Path, prediction_dir: Path) -> list[Path]:
    """Write result-<day>.json (the file the site reads) and REPORT-<day>.md. A dry run may not write into the
    prediction folder: only a complete run can become the published result."""
    if not result["complete"] and out_dir.resolve() == prediction_dir.resolve():
        raise SystemExit(f"Dry run: cutoff or FTC source snapshot not verified; refusing to write into {prediction_dir}. "
                         "Use another --out-dir.")
    if out_dir.resolve() == prediction_dir.resolve() and any(h["passed"] is None for h in result["hypotheses"]):
        raise SystemExit("A hypothesis is not evaluable: refusing to publish without a denominator")
    out_dir.mkdir(parents=True, exist_ok=True)
    data = result
    files = [out_dir / f"result-{result['available_on']}.json", out_dir / f"REPORT-{result['available_on']}.md"]
    files[0].write_bytes((json.dumps(data, indent=2) + "\n").encode("utf-8"))
    files[1].write_bytes(report(result).encode("utf-8"))
    return files


def _verified_evaluation(pred: Path, test_dir: Path, frozen):
    result_path = pred / f"result-{AVAILABLE_ON}.json"
    report_path = pred / f"REPORT-{AVAILABLE_ON}.md"
    saved = json.loads(result_path.read_text(encoding="utf-8"))
    if not saved.get("complete") or any(h.get("passed") is None for h in saved.get("hypotheses", [])):
        raise SystemExit("Published forward result is incomplete or not evaluable")
    fresh, cohorts = _evaluate(frozen, test_dir, today=saved["checked_on"])
    if saved != fresh:
        raise SystemExit("Published forward result differs from archived FTC inputs and frozen lists")
    if report_path.read_text(encoding="utf-8") != report(fresh):
        raise SystemExit("Published forward report differs from its verified JSON")
    return fresh, cohorts


def verify_published(pred: Path, test_dir: Path) -> None:
    """Re-score committed FTC inputs and compare every result field and report byte."""
    _verified_evaluation(pred, test_dir, _load(pred))


def _rank_geographic(numbers, budget: int) -> set[str]:
    counts = Counter(n[:6] for n in numbers if n[:3] not in TOLL_FREE)
    return set(sorted(counts, key=lambda b: (-counts[b], b))[:budget])


def training_selection(pred: Path, dirs: list[Path]) -> dict:
    """Compare prefix selections using only the original, verified training files."""
    manifest, _, _, geographic, seen = _load(pred)
    budget = len(geographic)
    if budget == 0 or budget != manifest["frozen"]["geographic_ranges"]:
        raise SystemExit("The frozen geographic range budget is missing or inconsistent")
    expected = manifest["training_files_sha256"]
    paths = {}
    for directory in dirs:
        for path in directory.glob("*.csv.gz"):
            if path.name not in expected:
                continue
            if path.name in paths:
                raise SystemExit(f"Training archive appears twice: {path.name}")
            paths[path.name] = path
    for name, digest in sorted(expected.items()):
        if name not in paths:
            raise SystemExit(f"Missing frozen training archive: {name}")
        if hashlib.sha256(gzip.decompress(paths[name].read_bytes())).hexdigest() != digest:
            raise SystemExit(f"Frozen training archive changed: {name}")

    reports = _reports(paths.values())
    if {r.number for r in reports} != seen:
        raise SystemExit("Training archives do not reproduce the frozen seen-number list")
    eligible = {r.number for r in reports if not r.neighbor}
    eligible_counts = Counter(n[:6] for n in eligible if n[:3] not in TOLL_FREE)
    min_numbers = manifest["rule"]["min_distinct_numbers_per_range"]
    if {b for b, count in eligible_counts.items() if count >= min_numbers} != geographic:
        raise SystemExit("Training archives do not reproduce the frozen geographic range list")

    naive = _rank_geographic(seen, budget)
    without_matches = _rank_geographic(eligible, budget)
    return {
        "analysis": "Training selection only. No estimate of fraud, analyst accuracy, or future coverage.",
        "training_files": len(paths),
        "training_cutoff": manifest["training"]["last_filing_day"],
        "range_budget_per_method": budget,
        "selected_by_both": len(naive & geographic),
        "naive_only": len(naive - geographic),
        "dropnet_only": len(geographic - naive),
        "naive_selected_lost_when_area_code_matches_excluded": len(naive - without_matches),
        "naive_selected_below_dropnet_minimum_without_matches": sum(
            eligible_counts[b] < min_numbers for b in naive
        ),
    }


def compare_naive(pred: Path, test_dir: Path) -> dict:
    """Score a post-hoc equal-prefix-budget control on the verified forward cohorts."""
    frozen = _load(pred)
    manifest, numbers, _, geographic, seen = frozen
    published, cohorts = _verified_evaluation(pred, test_dir, frozen)
    budget = len(geographic)
    if budget == 0 or budget != manifest["frozen"]["geographic_ranges"]:
        raise SystemExit("The frozen geographic range budget is missing or inconsistent")

    # The archived seen-number list covers every distinct training number, including area-code matches.
    naive = _rank_geographic(seen, budget)
    if len(naive) < budget:
        raise SystemExit("Fewer geographic training prefixes than the frozen range budget")

    def coverage(records, ranges):
        hits = sum(r.number in numbers or r.number[:6] in ranges for r in records)
        # Repeat numbers already covered by a prefix count once.
        capacity = len(ranges) * 10_000 + sum(n[:6] not in ranges for n in numbers)
        return {"hits": hits, "share": round(hits / len(records), 6) if records else None,
                "possible_numbers": capacity, "hits_per_million_possible_numbers": round(hits * 1_000_000 / capacity, 1)}

    return {
        "analysis": "Post-hoc comparison, outside the pre-registered hypotheses",
        "training_cutoff": published["training_cutoff"],
        "available_on": published["available_on"],
        "range_budget_per_method": budget,
        "common_frozen_repeat_numbers": len(numbers),
        "naive_ranking": ("Distinct training numbers per geographic prefix, including area-code matches, descending. "
                          "Ties use ascending prefix."),
        "cohorts": {
            key: {"definition": published["cohorts"][key], "complaints": len(records),
                  "repeat_only_hits": published[key]["hits"]["numbers_only"],
                  "dropnet": coverage(records, geographic), "naive": coverage(records, naive)}
            for key, records in cohorts.items()
        },
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze"); f.add_argument("dirs", nargs="+", type=Path); f.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("check"); c.add_argument("--prediction", type=Path, required=True); c.add_argument("--test-dir", type=Path, required=True)
    c.add_argument("--out-dir", type=Path, help="write result-<day>.json (read by the site) and REPORT-<day>.md here")
    s = sub.add_parser("capture"); s.add_argument("--prediction", type=Path, required=True)
    s.add_argument("--test-dir", type=Path, required=True)
    v = sub.add_parser("verify"); v.add_argument("--prediction", type=Path, required=True)
    v.add_argument("--test-dir", type=Path, required=True)
    n = sub.add_parser("compare-naive", help="print a post-hoc comparison against an equal-budget geographic ranking")
    n.add_argument("--prediction", type=Path, required=True)
    n.add_argument("--test-dir", type=Path, required=True)
    d = sub.add_parser("training-selection", help="compare prefix selections on verified training files only")
    d.add_argument("--prediction", type=Path, required=True)
    d.add_argument("dirs", nargs="+", type=Path)
    a = ap.parse_args()
    if a.cmd == "freeze":
        result = freeze(a.dirs, a.out)
    elif a.cmd == "capture":
        manifest = json.loads((a.prediction / "manifest.json").read_text(encoding="utf-8"))
        result = capture_snapshot(a.test_dir, manifest["training"]["last_file"], AVAILABLE_ON)
    elif a.cmd == "verify":
        verify_published(a.prediction, a.test_dir)
        print("published forward result: OK")
        raise SystemExit(0)
    elif a.cmd == "compare-naive":
        result = compare_naive(a.prediction, a.test_dir)
    elif a.cmd == "training-selection":
        result = training_selection(a.prediction, a.dirs)
    else:
        result = check(a.prediction, a.test_dir)
        if a.out_dir:
            for path in write_outputs(result, a.out_dir, a.prediction):
                print(f"wrote {path}")
    print(json.dumps(result, indent=2))

import csv
import json
from collections import Counter
from pathlib import Path


def test_replay_study_has_the_same_range_assignments_in_both_tools():
    docs = Path(__file__).resolve().parents[1] / "docs"
    study = docs / "study" / "replay"
    graph = json.loads((docs / "data" / "graph-browser.json").read_text(encoding="utf-8"))
    flagged = {pool["block"] for pool in graph["pools"]}
    with (study / "ranges.csv").open(encoding="utf-8", newline="") as source:
        baseline = {
            row["range"]: (row["prefix_holder_ocn"], row["prefix_holder"])
            for row in csv.DictReader(source)
        }
    assert baseline == {
        row["block"]: (row["ocn"], row["carrier"])
        for row in graph["numbering"]["holders"] if row["block"] in flagged and row["block"] in baseline
    }

    endpoints = {"771999", "689999"}  # Public practice case
    outcomes = Counter()
    with (study / "cases.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            start, related, claim = row["start_range"], row["other_range"], row["claimed_ocn"]
            assert start != related and endpoints.isdisjoint({start, related})
            endpoints.update((start, related))
            left, right = baseline[start][0], baseline[related][0]
            decision = "different holders" if left != right else "verified" if left == claim else "wrong OCN"
            outcomes[(row["case"][0], decision)] += 1
    assert outcomes == {
        (group, decision): count
        for group in ("A", "B")
        for decision, count in (("verified", 2), ("different holders", 1), ("wrong OCN", 1))
    }

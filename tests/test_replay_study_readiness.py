"""Keep the unrun recipient study's two tools and answer key on one snapshot."""

import csv
import json
from pathlib import Path


ROOT = Path(__file__).parents[1]
STUDY = ROOT / "docs" / "study" / "replay"


def test_recipient_cases_match_the_table_and_published_graph_slice():
    graph = json.loads((ROOT / "docs" / "data" / "graph.json").read_text(encoding="utf-8"))
    graph_holders = {row["block"]: row["ocn"] for row in graph["numbering"]["holders"]}
    flagged = {row["block"] for row in graph["pools"]}
    with (STUDY / "ranges.csv").open(encoding="utf-8", newline="") as source:
        table_holders = {row["range"]: row["prefix_holder_ocn"] for row in csv.DictReader(source)}
    with (STUDY / "cases.csv").open(encoding="utf-8", newline="") as source:
        cases = list(csv.DictReader(source))

    expected = {"A1": True, "A2": False, "A3": True, "A4": False,
                "B1": False, "B2": True, "B3": False, "B4": True}
    assert {case["case"] for case in cases} == set(expected)
    for case in cases:
        start, other, claim = case["start_range"], case["other_range"], case["claimed_ocn"]
        assert start in flagged and other in flagged
        assert graph_holders[start] == table_holders[start]
        assert graph_holders[other] == table_holders[other]
        assert (graph_holders[start] == graph_holders[other] == claim) is expected[case["case"]]

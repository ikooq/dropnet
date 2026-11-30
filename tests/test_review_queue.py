import json
from pathlib import Path

from scripts.review_queue import compare


def test_holder_breaks_only_exact_complaint_ties():
    candidates = {
        "100000": (4, 4, False), "100001": (3, 20, True), "100002": (4, 5, False),
        "100003": (4, 4, True), "100004": (4, 3, True),
    }
    results = compare(candidates, {"100000", "100003", "100004"}, budgets=(1, 2, 5))
    assert results[0]["replaced"] == 0  # more reports outrank carrier context
    assert results[1] == {"reviewed": 2, "complaints_only": 1, "with_holder": 1,
                          "replaced": 1, "added_flagged_later": 1, "displaced_flagged_later": 1}
    assert results[2]["complaints_only"] == results[2]["with_holder"] == 3


def test_published_queue_keeps_the_same_budget_and_accounts_for_swaps():
    data = json.loads((Path(__file__).resolve().parents[1] / "docs/triage/results.json").read_text())
    assert len(data["windows"]) == 4
    for window in data["windows"]:
        assert [row["reviewed"] for row in window["budgets"]] == [100, 500, 1000]
        for row in window["budgets"]:
            assert max(row["added_flagged_later"], row["displaced_flagged_later"]) <= row["replaced"]
            assert row["with_holder"] - row["complaints_only"] == (
                row["added_flagged_later"] - row["displaced_flagged_later"]
            )

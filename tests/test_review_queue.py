import json
from pathlib import Path

from fractions import Fraction

from scripts.review_queue import compare, queue_rows, random_tie_expected, ranks_for


TRIAGE = Path(__file__).resolve().parents[1] / "docs/triage"


def test_holder_breaks_only_exact_complaint_ties():
    candidates = {
        "100000": (4, 4, False), "100001": (3, 20, True), "100002": (4, 5, False),
        "100003": (4, 4, True), "100004": (4, 3, True),
    }
    results = compare(candidates, {"100000", "100003", "100004"}, budgets=(1, 2, 5))
    assert results[0]["replaced"] == 0  # more reports outrank carrier context
    assert results[1] == {"reviewed": 2, "complaints_only": 1, "with_holder": 1,
                          "random_tie_expected": {"numerator": 1, "denominator": 1},
                          "replaced": 1, "added_flagged_later": 1, "displaced_flagged_later": 1,
                          "incoming_example": {"range": "100003", "eligible_numbers_before": 4,
                                               "reports_before": 4, "complaints_rank": 3,
                                               "holder_rank": 2, "flagged_later": True},
                          "displaced_example": {"range": "100000", "eligible_numbers_before": 4,
                                                "reports_before": 4, "complaints_rank": 2,
                                                "holder_rank": 3, "flagged_later": True}}
    assert results[2]["complaints_only"] == results[2]["with_holder"] == 3


def test_random_tie_baseline_is_exact_at_boundary_and_ignores_holder_priority():
    candidates = {
        "100001": (4, 5, False),
        "100002": (4, 4, True),
        "100003": (4, 4, False),
        "100004": (4, 4, False),
        "100005": (3, 20, True),
    }
    later = {"100001", "100002", "100004", "100005"}
    assert random_tie_expected(candidates, later, 2) == Fraction(5, 3)
    assert random_tie_expected(candidates, later, 4) == 3
    assert random_tie_expected(candidates, later, 5) == 4
    assert compare(candidates, later, budgets=(2,))[0]["random_tie_expected"] == {
        "numerator": 5, "denominator": 3,
    }


def test_published_queue_keeps_the_same_budget_and_accounts_for_swaps():
    data = json.loads((TRIAGE / "results.json").read_text())
    assert len(data["windows"]) == 4
    for window in data["windows"]:
        assert [row["reviewed"] for row in window["budgets"]] == [100, 500, 1000]
        for row in window["budgets"]:
            assert max(row["added_flagged_later"], row["displaced_flagged_later"]) <= row["replaced"]
            assert row["with_holder"] - row["complaints_only"] == (
                row["added_flagged_later"] - row["displaced_flagged_later"]
            )
            expected = row["random_tie_expected"]
            assert expected["denominator"] > 0
            assert 0 <= Fraction(expected["numerator"], expected["denominator"]) <= row["reviewed"]
            incoming, displaced = row["incoming_example"], row["displaced_example"]
            if not row["replaced"]:
                assert incoming is displaced is None
                continue
            assert incoming["range"] != displaced["range"]
            assert incoming["holder_rank"] <= row["reviewed"] < incoming["complaints_rank"]
            assert displaced["complaints_rank"] <= row["reviewed"] < displaced["holder_rank"]
            assert incoming["flagged_later"] is bool(row["added_flagged_later"])
            assert displaced["flagged_later"] is bool(row["displaced_flagged_later"])


def test_published_random_control_and_claims_agree():
    root = TRIAGE.parents[1]
    data = json.loads((TRIAGE / "results.json").read_text(encoding="utf-8"))
    at_500 = [next(row for row in week["budgets"] if row["reviewed"] == 500)
              for week in data["windows"]]
    expected = sum((Fraction(row["random_tie_expected"]["numerator"],
                             row["random_tie_expected"]["denominator"]) for row in at_500), Fraction())
    assert f"{float(expected):,.2f}" == "1,010.76"
    assert sum(row["with_holder"] for row in at_500) == 1019
    assert sum(row["complaints_only"] for row in at_500) == 1004
    for name in ("README.md", "docs/EVIDENCE.md", "docs/devpost.md"):
        assert "1,010.76" in (root / name).read_text(encoding="utf-8")


def test_as_of_queue_keeps_both_sides_of_the_cutoff_and_only_prior_features():
    candidates = {"200001": (3, 4, False), "200002": (3, 4, True), "200003": (0, 2, False)}
    holdings = {"200001": ("A", 300), "200002": ("B", 200), "200003": ("A", 300)}
    rows = queue_rows(candidates, ranks_for(candidates), holdings, {"A": 0, "B": 20}, 1)
    assert rows == [
        {"range": "200002", "eligible_numbers": 3, "reports": 4, "complaints_rank": 2, "holder_rank": 1,
         "holder": "B", "holder_is_leading": True, "holder_flagged": 20, "holder_ranges": 200},
        {"range": "200001", "eligible_numbers": 3, "reports": 4, "complaints_rank": 1, "holder_rank": 2,
         "holder": "A", "holder_is_leading": False, "holder_flagged": 0, "holder_ranges": 300},
    ]


def test_published_as_of_queues_reproduce_every_budget_and_split():
    replay = json.loads((TRIAGE / "results.json").read_text(encoding="utf-8"))
    for window in replay["windows"]:
        data = json.loads((TRIAGE / f"queue-{window['start']}.json").read_text(encoding="utf-8"))
        assert set(data) == {"start", "rows"} and data["start"] == window["start"]
        rows = data["rows"]
        by_range = {row["range"]: row for row in rows}
        assert len(by_range) == len(rows)
        for row in rows:
            assert set(row) == {
                "range", "eligible_numbers", "reports", "complaints_rank", "holder_rank",
                "holder", "holder_is_leading", "holder_flagged", "holder_ranges", "filing_days",
            }
            assert 0 <= row["eligible_numbers"] < replay["flag_threshold"]
            assert row["reports"] >= max(1, row["eligible_numbers"])
            filing_days = row["filing_days"]
            dates = [filing["day"] for filing in filing_days]
            assert dates == sorted(set(dates)) and dates[-1] < window["start"]
            assert all(filing["reports"] > 0 for filing in filing_days)
            assert sum(filing["reports"] for filing in filing_days) == row["reports"]
            assert min(row["complaints_rank"], row["holder_rank"]) <= 1000
        for ranking in ("complaints_rank", "holder_rank"):
            top = sorted((row for row in rows if row[ranking] <= 1000), key=lambda row: row[ranking])
            assert [row[ranking] for row in top] == list(range(1, 1001))
            assert top == sorted(top, key=lambda row: (
                -row["eligible_numbers"], -row["reports"],
                -(ranking == "holder_rank" and row["holder_is_leading"]), row["range"],
            ))
        for budget in window["budgets"]:
            limit = budget["reviewed"]
            incoming = {row["range"] for row in rows if row["holder_rank"] <= limit < row["complaints_rank"]}
            displaced = {row["range"] for row in rows if row["complaints_rank"] <= limit < row["holder_rank"]}
            assert len(incoming) == len(displaced) == budget["replaced"]
            for name, changed in (("incoming_example", incoming), ("displaced_example", displaced)):
                if example := budget[name]:
                    assert example["range"] in changed
                    row = by_range[example["range"]]
                    assert (row["eligible_numbers"], row["reports"], row["complaints_rank"], row["holder_rank"]) == (
                        example["eligible_numbers_before"], example["reports_before"],
                        example["complaints_rank"], example["holder_rank"],
                    )

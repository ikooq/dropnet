import csv
import json
from pathlib import Path

import pytest

from scripts.summarize_replay_study import FIELDS, ORDERS, answer_key, summarize


def write_ledger(tmp_path, rows):
    ledger = tmp_path / "ledger.csv"
    with ledger.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return ledger


def session(participant, order):
    return [{
        "session_id": participant, "order": order, "tool": ORDERS[order][case[0]], "case": case,
        "status": "answered", "elapsed_seconds": 10 * (1 + index % 4),
        "answer": "verified" if ocn else "unverified", "answer_ocn": ocn or "",
    } for index, (case, ocn) in enumerate(answer_key().items())]


def test_summary_scores_exact_ocn_and_uses_complete_paired_times(tmp_path):
    first = session("P01", "1")
    first[0].update(answer_ocn="839J")  # Correct decision, wrong claimed OCN.
    first[4].update(elapsed_seconds=10)
    first[5].update(elapsed_seconds=15, answer_ocn="029f")
    first[6].update(elapsed_seconds=20)
    first[7].update(status="timeout", elapsed_seconds=90, answer="", answer_ocn="")

    second = session("P02", "2")
    second[0].update(status="technical_failure", elapsed_seconds=7, answer="", answer_ocn="", incident="browser")
    second[4].update(elapsed_seconds="", answer="unsure")

    third = session("P03", "3")
    for row in third[3:]:
        row.update(status="withdrawn", elapsed_seconds="", answer="", answer_ocn="")

    report = summarize(write_ledger(tmp_path, first + second + third))
    assert report["completed_sessions"] == 2
    assert report["withdrawn_sessions"] == 1
    assert report["completed_by_order"] == {"1": 1, "2": 1, "3": 0, "4": 0}
    assert report["tools"]["tables"] == {
        "assigned": 8, "correct": 6, "answered": 8, "timeout": 0, "technical_failure": 0,
        "missing_elapsed": 1, "technical_incidents": {},
    }
    assert report["tools"]["dropnet"] == {
        "assigned": 8, "correct": 6, "answered": 6, "timeout": 1, "technical_failure": 1,
        "missing_elapsed": 0, "technical_incidents": {"browser": 1},
    }
    assert report["paired_sessions"] == 1
    assert report["completed_sessions_without_paired_time"] == 1
    assert report["median_paired_difference_seconds_dropnet_minus_tables"] == -7.5
    assert "P01" not in json.dumps(report)


@pytest.mark.parametrize(("change", "message"), [
    ({"tool": "dropnet"}, "assigned order"),
    ({"session_id": "Name"}, "anonymous ID"),
    ({"elapsed_seconds": "NaN"}, "elapsed time"),
    ({"status": "timeout", "answer": "", "answer_ocn": ""}, "90 seconds"),
    ({"status": "technical_failure", "answer": "", "answer_ocn": ""}, "incident code"),
])
def test_invalid_row_is_rejected(tmp_path, change, message):
    rows = session("P01", "1")
    rows[0].update(change)
    with pytest.raises(ValueError, match=message):
        summarize(write_ledger(tmp_path, rows))


def test_duplicate_and_missing_cases_are_rejected(tmp_path):
    rows = session("P01", "1")
    with pytest.raises(ValueError, match="duplicate case"):
        summarize(write_ledger(tmp_path, rows + rows[:1]))
    with pytest.raises(ValueError, match="every assigned case"):
        summarize(write_ledger(tmp_path, rows[:-1]))


def test_blank_template_has_no_sessions_or_timing_claim(tmp_path):
    template = Path(__file__).resolve().parents[1] / "docs" / "study" / "replay" / "results-template.csv"
    report = summarize(template)
    assert report == summarize(write_ledger(tmp_path, []))
    assert report["completed_sessions"] == report["paired_sessions"] == 0
    assert report["median_paired_difference_seconds_dropnet_minus_tables"] is None

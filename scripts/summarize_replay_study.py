"""Score the private recipient-study ledger against the fixed replay cases."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path
from statistics import median


STUDY = Path(__file__).resolve().parents[1] / "docs" / "study" / "replay"
ORDERS = {
    "1": {"A": "tables", "B": "dropnet"},
    "2": {"A": "dropnet", "B": "tables"},
    "3": {"A": "dropnet", "B": "tables"},
    "4": {"A": "tables", "B": "dropnet"},
}
FIELDS = ("session_id", "order", "tool", "case", "status", "elapsed_seconds", "answer", "answer_ocn", "incident")
INCIDENTS = ("connection", "browser", "spreadsheet", "moderator", "other")
LIMIT = 90


def answer_key() -> dict[str, str | None]:
    with (STUDY / "ranges.csv").open(encoding="utf-8", newline="") as source:
        holders = {row["range"]: row["prefix_holder_ocn"] for row in csv.DictReader(source)}
    key = {}
    with (STUDY / "cases.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            start, other, ocn = row["start_range"], row["other_range"], row["claimed_ocn"]
            key[row["case"]] = ocn if holders[start] == holders[other] == ocn else None
    return key


def read_ledger(path: Path, key: dict[str, str | None]) -> dict:
    sessions = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        ledger = csv.DictReader(source, strict=True)
        if tuple(ledger.fieldnames or ()) != FIELDS:
            raise ValueError("CSV header does not match results-template.csv")
        for raw in ledger:
            line = ledger.line_num
            if None in raw or None in raw.values():
                raise ValueError(f"Line {line}: wrong number of columns")
            row = {field: value.strip() for field, value in raw.items()}
            if not any(row.values()):
                continue
            session, order, tool, case, status, elapsed, answer, ocn, incident = (row[field] for field in FIELDS)
            ocn = ocn.upper()
            if not re.fullmatch(r"P[0-9]{2,}", session) or order not in ORDERS or case not in key:
                raise ValueError(f"Line {line}: expected an anonymous ID (P01), order 1–4 and a known case")
            if tool != ORDERS[order][case[0]]:
                raise ValueError(f"Line {line}: tool does not match the assigned order and case")
            assigned_order, tasks = sessions.setdefault(session, (order, {}))
            if order != assigned_order or case in tasks:
                raise ValueError(f"Line {line}: inconsistent order or duplicate case")

            try:
                seconds = float(elapsed) if elapsed else None
            except ValueError:
                raise ValueError(f"Line {line}: elapsed time must be a number or blank") from None
            if seconds is not None and not 0 < seconds <= LIMIT:
                raise ValueError(f"Line {line}: elapsed time must be greater than zero and at most {LIMIT}")
            if status == "answered":
                if (answer not in ("verified", "unverified", "unsure") or incident
                        or (ocn and (answer != "verified" or not re.fullmatch(r"[A-Z0-9]{4}", ocn)))):
                    raise ValueError(f"Line {line}: invalid answer, OCN or incident for an answered task")
            elif status == "timeout":
                if seconds != LIMIT or answer or ocn or incident:
                    raise ValueError(f"Line {line}: record a timeout as {LIMIT} seconds with answer and incident blank")
            elif status == "technical_failure":
                if incident not in INCIDENTS or answer or ocn:
                    raise ValueError(f"Line {line}: technical failure needs an incident code and no answer")
            elif status == "withdrawn":
                if seconds is not None or answer or ocn or incident:
                    raise ValueError(f"Line {line}: leave time, answer and incident blank for a withdrawn case")
            else:
                raise ValueError(f"Line {line}: unknown status")
            correct = status == "answered" and (
                answer == "unverified" if key[case] is None else answer == "verified" and ocn == key[case]
            )
            tasks[case] = (tool, status, seconds, correct, incident)

    for session, (_, tasks) in sessions.items():
        if tasks.keys() != key.keys():
            raise ValueError(f"{session}: expected one row for every assigned case, including withdrawals")
    return sessions


def summarize(path: Path) -> dict:
    sessions = read_ledger(path, answer_key())
    by_tool = {tool: Counter() for tool in ("tables", "dropnet")}
    incidents = {tool: Counter() for tool in by_tool}
    order_counts, paired = Counter(), []
    withdrawn = 0
    for order, tasks in sessions.values():
        if any(status == "withdrawn" for _, status, _, _, _ in tasks.values()):
            withdrawn += 1
            continue
        order_counts[order] += 1
        timings = {tool: [] for tool in by_tool}
        for tool, status, seconds, correct, incident in tasks.values():
            by_tool[tool]["assigned"] += 1
            by_tool[tool]["correct"] += correct
            by_tool[tool][status] += 1
            if seconds is None:
                by_tool[tool]["missing_elapsed"] += 1
            if status == "technical_failure":
                incidents[tool][incident] += 1
            elif seconds is not None:
                timings[tool].append(seconds)
        if all(len(times) == 4 for times in timings.values()):
            paired.append(median(timings["dropnet"]) - median(timings["tables"]))

    completed = sum(order_counts.values())
    return {
        "completed_sessions": completed,
        "withdrawn_sessions": withdrawn,
        "completed_by_order": {order: order_counts[order] for order in ORDERS},
        "tools": {
            tool: {
                **{field: counts[field] for field in (
                    "assigned", "correct", "answered", "timeout", "technical_failure", "missing_elapsed"
                )},
                "technical_incidents": dict(sorted(incidents[tool].items())),
            } for tool, counts in by_tool.items()
        },
        "paired_sessions": len(paired),
        "completed_sessions_without_paired_time": completed - len(paired),
        "median_paired_difference_seconds_dropnet_minus_tables": median(paired) if paired else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, help="private study CSV stored outside the repository")
    args = parser.parse_args()
    try:
        report = summarize(args.results)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

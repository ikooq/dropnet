"""Replay fixed-budget manual review queues from the checked-in Relate snapshot."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

from dropnet.ftc.campaigns import POOL_MIN_NUMBERS, pool_campaigns
from dropnet.ftc.parse import TOLL_FREE
from dropnet.store import open_store, rows

ROOT = Path(__file__).resolve().parents[1]
WINDOW_STARTS = ("2026-10-16", "2026-10-23", "2026-10-30", "2026-11-06")
BUDGETS = (100, 500, 1000)
HORIZON_DAYS = 7
TOP_HOLDERS = 10
MIN_HELD = 100


def compare(candidates, later, budgets=BUDGETS):
    """Candidates map prefixes to (eligible numbers, reports, leading-holder flag)."""
    def complaint_key(block):
        numbers, reports, _ = candidates[block]
        return -numbers, -reports

    baseline = sorted(candidates, key=lambda b: (*complaint_key(b), b))
    graph = sorted(candidates, key=lambda b: (*complaint_key(b), -candidates[b][2], b))
    baseline_rank = {block: rank for rank, block in enumerate(baseline, 1)}
    graph_rank = {block: rank for rank, block in enumerate(graph, 1)}

    def example(changed, ranks):
        if not changed:
            return None
        block = min(changed, key=lambda b: (b not in later, ranks[b]))
        numbers, reports, _ = candidates[block]
        return {"range": block, "eligible_numbers_before": numbers, "reports_before": reports,
                "complaints_rank": baseline_rank[block], "holder_rank": graph_rank[block],
                "flagged_later": block in later}

    results = []
    for budget in budgets:
        left, right = set(baseline[:budget]), set(graph[:budget])
        added, displaced = right - left, left - right
        results.append({
            "reviewed": len(left),
            "complaints_only": len(left & later),
            "with_holder": len(right & later),
            "replaced": len(added),
            "added_flagged_later": len(added & later),
            "displaced_flagged_later": len(displaced & later),
            "incoming_example": example(added, graph_rank),
            "displaced_example": example(displaced, baseline_rank),
        })
    return results


def replay(snapshot: Path) -> dict:
    def geographic(block):
        return block[:3] not in TOLL_FREE

    with open_store(snapshot, read_only=True) as conn:
        holdings = {r["block"]: (r["holder"], r["held"]) for r in rows(conn, """
            MATCH (b:Block)-[:HELD_BY]->(:Carrier)-[:PART_OF]->(g:CarrierGroup)
            RETURN b.npa_nxx AS block, g.name AS holder, g.codes_held AS held
        """)}
        windows = []
        before = {p["block"] for p in pool_campaigns(conn, until_day=WINDOW_STARTS[0]) if not p["toll_free"]}
        for start in WINDOW_STARTS:
            end = (date.fromisoformat(start) + timedelta(days=HORIZON_DAYS)).isoformat()
            counts = Counter(holdings[b][0] for b in before if b in holdings)
            rates = {group: Fraction(counts[group], held) for group, held in holdings.values()
                     if held >= MIN_HELD and counts[group]}
            leaders = set(sorted(rates, key=lambda group: (-rates[group], group))[:TOP_HOLDERS])
            candidates = {r["block"]: (r["numbers"], r["reports"], holdings[r["block"]][0] in leaders)
                          for r in rows(conn, """
                MATCH (r:Report)-[:FROM_NUMBER]->(n:Number)-[:IN_BLOCK]-(b:Block)
                WHERE r.day < $start
                WITH b, r, CASE WHEN r.neighbor = false THEN n.number END AS eligible
                RETURN b.npa_nxx AS block, count(r) AS reports, count(DISTINCT eligible) AS numbers
            """, {"start": start}) if r["block"] in holdings and r["block"] not in before and geographic(r["block"])}
            after = {p["block"] for p in pool_campaigns(conn, until_day=end) if not p["toll_free"]}
            later = after - before
            windows.append({"start": start, "end_exclusive": end, "candidates": len(candidates),
                            "candidates_flagged_later": len(candidates.keys() & later),
                            "budgets": compare(candidates, later)})
            before = after

    for window in windows:
        for budget in window["budgets"]:
            for field in ("incoming_example", "displaced_example"):
                example = budget[field]
                if example:
                    example["has_flagged_graph"] = example["range"] in before

    with snapshot.open("rb") as file:
        digest = hashlib.sha256()
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return {"snapshot_sha256": digest.hexdigest(), "flag_threshold": POOL_MIN_NUMBERS,
            "horizon_days": HORIZON_DAYS, "top_holders": TOP_HOLDERS, "min_held": MIN_HELD,
            "windows": windows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=ROOT / "data" / "ftc.rl")
    output_mode = parser.add_mutually_exclusive_group()
    output_mode.add_argument("--out", type=Path)
    output_mode.add_argument("--check", type=Path, metavar="RESULTS_JSON")
    args = parser.parse_args()
    result = replay(args.snapshot)
    if args.check:
        if json.loads(args.check.read_text(encoding="utf-8")) != result:
            parser.error(f"{args.check} differs from the replay")
        print("Review queue replay matches the checked-in results.")
        return
    output = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.write_text(output, encoding="utf-8", newline="\n")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()

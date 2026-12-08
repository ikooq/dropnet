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


def ranks_for(candidates):
    def complaint_key(block):
        numbers, reports, _ = candidates[block]
        return -numbers, -reports

    baseline = sorted(candidates, key=lambda b: (*complaint_key(b), b))
    graph = sorted(candidates, key=lambda b: (*complaint_key(b), -candidates[b][2], b))
    return tuple({block: rank for rank, block in enumerate(order, 1)} for order in (baseline, graph))


def random_tie_expected(candidates, later, budget):
    """Exact expected later flags when only exact complaint ties are randomized.

    The outcome is used to score a completed queue, never to order it.
    """
    ties = {}
    for block, (numbers, reports, _) in candidates.items():
        ties.setdefault((numbers, reports), []).append(block)
    remaining = min(budget, len(candidates))
    expected = Fraction()
    for key in sorted(ties, reverse=True):
        group = ties[key]
        selected = min(remaining, len(group))
        expected += Fraction(selected * len(later.intersection(group)), len(group))
        remaining -= selected
        if not remaining:
            break
    return expected


def compare(candidates, later, budgets=BUDGETS, *, ranks=None):
    """Candidates map prefixes to (eligible numbers, reports, leading-holder flag)."""
    baseline_rank, graph_rank = ranks if ranks is not None else ranks_for(candidates)
    baseline, graph = list(baseline_rank), list(graph_rank)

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
        random_expected = random_tie_expected(candidates, later, budget)
        results.append({
            "reviewed": len(left),
            "complaints_only": len(left & later),
            "with_holder": len(right & later),
            "random_tie_expected": {"numerator": random_expected.numerator,
                                    "denominator": random_expected.denominator},
            "replaced": len(added),
            "added_flagged_later": len(added & later),
            "displaced_flagged_later": len(displaced & later),
            "incoming_example": example(added, graph_rank),
            "displaced_example": example(displaced, baseline_rank),
        })
    return results


def queue_rows(candidates, ranks, holdings, flagged_counts, limit):
    baseline, graph = ranks
    result = []
    for block, graph_rank in graph.items():
        baseline_rank = baseline[block]
        if min(baseline_rank, graph_rank) > limit:
            continue
        numbers, reports, leading = candidates[block]
        holder, held = holdings[block]
        result.append({
            "range": block, "eligible_numbers": numbers, "reports": reports,
            "complaints_rank": baseline_rank, "holder_rank": graph_rank,
            "holder": holder, "holder_is_leading": leading,
            "holder_flagged": flagged_counts[holder], "holder_ranges": held,
        })
    return result


def add_filing_days(conn, queued, start):
    by_range = {row["range"]: row for row in queued}
    for row in queued:
        row["filing_days"] = []
    for filed in rows(conn, """
        MATCH (b:Block)<-[:IN_BLOCK]-(n:Number)<-[:FROM_NUMBER]-(r:Report)
        WHERE b.npa_nxx IN $blocks AND r.day < $start
        WITH b.npa_nxx AS block, r.day AS day, count(r) AS reports
        RETURN block, day, reports ORDER BY day
    """, {"blocks": list(by_range), "start": start}):
        by_range[filed["block"]]["filing_days"].append({"day": filed["day"], "reports": filed["reports"]})


def replay(snapshot: Path, *, queues: dict | None = None) -> dict:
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
            ranks = ranks_for(candidates)
            if queues is not None:
                queued = queue_rows(candidates, ranks, holdings, counts, max(BUDGETS))
                add_filing_days(conn, queued, start)
                queues[start] = {"start": start, "rows": queued}
            windows.append({"start": start, "end_exclusive": end, "candidates": len(candidates),
                            "candidates_flagged_later": len(candidates.keys() & later),
                            "budgets": compare(candidates, later, ranks=ranks)})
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
    parser.add_argument("--queues", type=Path, metavar="DIRECTORY",
                        help="also write or check the full as-of queues in this directory")
    args = parser.parse_args()
    queues = {} if args.queues is not None else None
    result = replay(args.snapshot, queues=queues)
    if queues is not None:
        for start, queue in queues.items():
            path = args.queues / f"queue-{start}.json"
            content = json.dumps(queue, ensure_ascii=False, separators=(",", ":")) + "\n"
            if args.check:
                if not path.is_file() or path.read_text(encoding="utf-8") != content:
                    parser.error(f"{path} differs from the as-of queue")
            else:
                path.write_text(content, encoding="utf-8", newline="\n")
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

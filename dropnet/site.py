"""Export a compact slice of the real FTC graph for the no-install browser demo (docs/ on GitHub Pages, Relate WASM)."""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from . import config, store
from .ftc import api, campaigns, early_warning, evaluate, numbering
from .ftc.date_quality import chronology
from .store import rows
from .tools import jsonable

SITE_DATA = config.ROOT / "docs" / "data" / "graph.json"
QUEUE_REPLAY = config.ROOT / "docs" / "triage" / "results.json"
SIMPLE_RANKING = "simple-geographic-ranking.csv"


def write_simple_ranking(conn: relate.Connection, out: Path, evaluation: dict) -> None:
    """Export the historical comparator's aggregate selection at the published budget."""
    cutoff = evaluation["split_day"]
    budget = evaluation["naive_geographic"]["block_rules"]
    selected = evaluate.simple_geographic_selection(conn, cutoff, budget)
    if len(selected) != budget:
        raise ValueError("The FTC snapshot has fewer geographic prefixes than the published ranking budget")
    with out.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.writer(csv_file, lineterminator="\n")
        writer.writerow(["rank", "prefix", "distinct_training_numbers", "training_filed_before"])
        writer.writerows((rank, prefix, count, cutoff) for rank, (prefix, count) in enumerate(selected, 1))


LOOKUP = config.ROOT / "docs" / "data" / "lookup.txt"
CODES = {"likely_spoofed": "s", "pool": "p", "repeat": "r", "single": "1"}
DEMO_NUMBER = "7719990716"
LOOKUP_PREVIEW_BLOCKS = {DEMO_NUMBER[:6], "866771", "365826"}


def write_lookup_preview(out: Path, lines: list[str]) -> None:
    """A fixed, small subset sent to every browser so the walkthrough can start immediately."""
    preview = [lines[0], *(line for line in lines[1:]
                          if (line[2:8] if line.startswith("B ") else line[:6]) in LOOKUP_PREVIEW_BLOCKS)]
    out.with_name("lookup-preview.txt").write_text("\n".join(preview) + "\n", encoding="utf-8", newline="\n")


def export_lookup(ftc_store: Path | str = config.DATA_DIR / "ftc.rl", out: Path | str = LOOKUP) -> dict:
    """Every reported number and every pool block, as a compact text file the browser demo fetches on demand.

    Same verdict rule as campaigns.assess_number:  B <block> <numbers> <reports>  |  <number> <reports> <s|p|r|1>
    The comment header lists exceptions where a p/r verdict has no report eligible for range flagging.
    """
    conn = store.open_store(ftc_store, read_only=True)
    try:
        pools = {r["b"]: r for r in rows(conn, """
            MATCH (c:FtcCampaign {kind: 'pool'})-[:USES_BLOCK]->(b:Block)
            RETURN b.npa_nxx AS b, c.numbers AS numbers, c.reports AS reports""")}
        nums = rows(conn, """MATCH (r:Report)-[:FROM_NUMBER]->(n:Number)
                             RETURN n.number AS n, count(r) AS c, sum(CASE WHEN r.neighbor THEN 1 ELSE 0 END) AS nb""")
        span = rows(conn, "MATCH (r:Report) RETURN min(r.day) AS a, max(r.day) AS b")[0]
    finally:
        conn.close()
    lines = [f"# dropnet lookup v1 {span['a']} {span['b']} — FTC Do Not Call reports (US public data)"]
    lines += [f"B {b} {p['numbers']} {p['reports']}" for b, p in sorted(pools.items())]
    counts = {}
    ineligible = []
    for x in sorted(nums, key=lambda x: x["n"]):
        if x["c"] <= 2 and x["nb"] == x["c"]:
            v = "likely_spoofed"
        elif x["n"][:6] in pools:
            v = "pool"
        elif x["c"] >= 3:
            v = "repeat"
        else:
            v = "single"
        counts[v] = counts.get(v, 0) + 1
        if v in {"pool", "repeat"} and x["nb"] == x["c"]:
            ineligible.append(x["n"])
        lines.append(f"{x['n']} {x['c']} {CODES[v]}")
    if ineligible:
        lines[0] += " | ineligible: " + " ".join(ineligible)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    write_lookup_preview(out, lines)
    return {"pool_blocks": len(pools), "numbers": len(nums), "verdicts": counts, "bytes": out.stat().st_size}



def export_date_quality(ftc_store: Path | str = config.DATA_DIR / "ftc.rl",
                        out: Path | str = config.ROOT / "docs" / "data" / "date-quality.json") -> dict:
    """Sparse issue index for the exact saved graph, with dates preserved."""
    conn = store.open_store(ftc_store, read_only=True)
    try:
        records = rows(conn, """MATCH (r:Report)-[:FROM_NUMBER]->(n:Number)
                       RETURN n.number AS n, r.id AS id, r.day AS filing, r.violation_day AS call""")
    finally:
        conn.close()
    issues = {}
    for r in records:
        state = chronology(r["filing"], r["call"])
        if state == "valid":
            continue
        entry = issues.setdefault(r["n"], {"call_after_filing": 0, "missing": 0, "invalid": 0, "examples": []})
        entry[state] += 1
        if state == "call_after_filing":
            entry["examples"].append({"report_id": r["id"], "filing_date": r["filing"], "reported_call_date": r["call"]})
    for entry in issues.values():
        entry["examples"] = sorted(entry["examples"], key=lambda x: x["report_id"] or "")[:5]
    days = [r["filing"] for r in records if r["filing"]]
    result = {"reports": len(records), "first_day": min(days) if days else None,
              "last_day": max(days) if days else None, "issues": dict(sorted(issues.items()))}
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return {"reports": len(records), "numbers_with_date_issues": len(issues)}


def range_flag_evidence(conn, blocks: list[str]) -> dict[str, dict]:
    """Run the same filing-day replay as the early-warning example, separately for each range."""
    by_block = defaultdict(list)
    for r in rows(conn, """
        MATCH (b:Block)<-[:IN_BLOCK]-(n:Number)<-[:FROM_NUMBER]-(r:Report)
        WHERE b.npa_nxx IN $blocks
        RETURN n.number AS n, b.npa_nxx AS b, r.day AS d, r.neighbor AS nb
    """, {"blocks": blocks}):
        by_block[r["b"]].append((r["n"], r["b"], r["d"], bool(r["nb"])))
    evidence = {}
    for block, reports in by_block.items():
        example = early_warning.example(reports)
        if example:
            evidence[block] = {"flag_day": example["flag_day"],
                               "numbers_first_seen_after_flag": example["numbers_after_flag"],
                               "all_numbers": example["numbers"]}
    return evidence


def write_browser_graph(out: Path, graph: dict) -> None:
    """Project the snapshot to the fields the WASM graph and its UI actually consume."""
    pool_fields = (
        "block", "id", "numbers", "reports", "all_reports", "states", "toll_free",
        "first_day", "last_day", "subjects", "flag_day", "numbers_first_seen_after_flag",
        "all_numbers", "nums",
    )
    browser = {
        **graph,
        "pools": [{key: pool[key] for key in pool_fields if key in pool} for pool in graph["pools"]],
    }
    out.with_name("graph-browser.json").write_text(
        json.dumps(browser, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n"
    )


def queue_graph_ids(path: Path) -> set[str]:
    replay = json.loads(path.read_text(encoding="utf-8"))
    return {
        f"POOL-{example['range']}"
        for window in replay["windows"]
        for budget in window["budgets"]
        for example in (budget["incoming_example"], budget["displaced_example"])
        if example and example["has_flagged_graph"]
    }


def export(ftc_store: Path | str = config.DATA_DIR / "ftc.rl", out: Path | str = SITE_DATA,
           eval_path: Path | str = config.DATA_DIR / "ftc" / "eval.json", top: int = 200, per_pool: int = 40,
           queue_path: Path | None = None) -> dict:
    conn = store.open_store(ftc_store, read_only=True)
    try:
        pools = api.campaign_list(conn, top, "pool")
        sample = DEMO_NUMBER[:6]
        network = numbering.range_network(conn, sample)
        # Keep the headline pools and include the small public walkthrough even below the top cutoff.
        extra = {f"POOL-{sample}", *(r["campaign"] for r in network["related"])} if network else set()
        if queue_path:
            extra.update(queue_graph_ids(queue_path))
        exported = {p["id"] for p in pools}
        if extra - exported:
            pools.extend(jsonable(dict(r["c"].items())) for r in rows(conn, """
                MATCH (c:FtcCampaign {kind: 'pool'}) WHERE c.id IN $extra
                RETURN c ORDER BY c.reports DESC, c.id
            """, {"extra": sorted(extra - exported)}))
        for p in pools:
            p["block"] = p["id"].replace("POOL-", "")
        flag_evidence = range_flag_evidence(conn, [p["block"] for p in pools if not p["toll_free"]])
        for p in pools:
            if p["block"] in flag_evidence:
                p.update(flag_evidence[p["block"]])
            nums = rows(conn, """
                MATCH (:FtcCampaign {id: $id})-[:USES_BLOCK]->(:Block)<-[:IN_BLOCK]-(n:Number)<-[:FROM_NUMBER]-(r:Report)
                WITH n, count(r) AS reps, sum(CASE WHEN r.neighbor THEN 1 ELSE 0 END) AS nb
                RETURN n.number AS number, n.reports AS reports,
                       CASE WHEN reps <= 2 AND nb = reps THEN 'likely_spoofed' ELSE 'pool' END AS verdict
                ORDER BY reports DESC, number LIMIT $k""", {"id": p["id"], "k": per_pool})
            keep = {n["number"] for n in nums}
            st = rows(conn, """
                MATCH (:FtcCampaign {id: $id})-[:USES_BLOCK]->(:Block)<-[:IN_BLOCK]-(n:Number)<-[:FROM_NUMBER]-(r:Report)
                OPTIONAL MATCH (r)-[:VICTIM_IN]->(s:State)
                RETURN n.number AS number, s.name AS state, count(r) AS c""", {"id": p["id"]})
            p["all_reports"] = sum(x["c"] for x in st)
            sb = rows(conn, """
                MATCH (:FtcCampaign {id: $id})-[:USES_BLOCK]->(:Block)<-[:IN_BLOCK]-(n:Number)<-[:FROM_NUMBER]-(r:Report)
                MATCH (r)-[:ABOUT]->(s:Subject)
                RETURN n.number AS number, s.code AS subject, count(r) AS c""", {"id": p["id"]})
            for n in nums:
                n["states"] = {x["state"]: x["c"] for x in st if x["number"] == n["number"] and x["state"]}
                n["subjects"] = {x["subject"]: x["c"] for x in sb if x["number"] == n["number"]}
            p["nums"] = [n for n in nums if n["number"] in keep]  # p["numbers"] stays the pool's total count
        holders = rows(conn, """
            MATCH (b:Block)-[:HELD_BY]->(c:Carrier)-[:PART_OF]->(g:CarrierGroup)
            WHERE b.npa_nxx IN $blocks
            RETURN b.npa_nxx AS block, c.ocn AS ocn, g.name AS carrier ORDER BY block, ocn
        """, {"blocks": [p["block"] for p in pools]})
        subblocks = rows(conn, """
            MATCH (s:SubBlock {id: $sub})-[:PART_OF]->(b:Block)
            MATCH (s)-[:ASSIGNED_TO]->(c:Carrier)-[:PART_OF]->(g:CarrierGroup)
            RETURN s.id AS subblock, b.npa_nxx AS block, c.ocn AS ocn, g.name AS carrier ORDER BY subblock, ocn
        """, {"sub": DEMO_NUMBER[:7]}) if any(p["block"] == sample for p in pools) else []
        full_assignments = rows(conn, """
            MATCH (:FtcCampaign {kind: 'pool'})-[:USES_BLOCK]->(b:Block)-[:HELD_BY]->(c:Carrier)
            RETURN DISTINCT c.ocn AS ocn, b.npa_nxx AS range ORDER BY ocn, range
        """)
        flagged_count = Counter(r["ocn"] for r in full_assignments)
        ocns = sorted({r["ocn"] for r in holders + subblocks})
        data = {"summary": api.summary(conn), "profile": campaigns.spoofing_profile(conn), "states": api.states(conn),
                "pools": pools, "networks": api.networks(conn),
                "numbering": {"holders": holders, "subblocks": subblocks,
                              "flagged_totals_by_ocn": {ocn: flagged_count[ocn] for ocn in ocns}},
                "eval": json.loads(Path(eval_path).read_text(encoding="utf-8")) if Path(eval_path).exists() else None,
                "source": "FTC Do Not Call complaint data (US public data)", "caution": campaigns.CAUTION}
        carriers = {"carriers": numbering.carrier_ranking(conn, 15), "caution": numbering.CAUTION}
        if data["eval"] and data["eval"].get("naive_geographic"):
            ranking_path = Path(out).with_name(SIMPLE_RANKING)
            ranking_path.parent.mkdir(parents=True, exist_ok=True)
            write_simple_ranking(conn, ranking_path, data["eval"])
    finally:
        conn.close()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    write_browser_graph(out, data)
    out.with_name("numbering-preview.json").write_text(
        json.dumps(data["numbering"], ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8", newline="\n",
    )
    out.with_name("carriers.json").write_text(
        json.dumps(carriers, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n"
    )
    with out.with_name("flagged-ranges-by-ocn.csv").open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=["ocn", "range"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(full_assignments)
    return json.loads(out.read_text(encoding="utf-8"))

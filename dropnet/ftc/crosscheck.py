"""Independent check: do the FCC's own consumer complaints (a different agency, a different intake) point at the
same number ranges as the pools Dropnet found in FTC reports? Compared against random reported blocks."""
from __future__ import annotations

import gzip
import json
import random
import re
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

import relate

from ..store import rows
from .campaigns import pool_campaigns

FCC_URL = "https://opendata.fcc.gov/resource/3xyp-aqkj.json"


def fetch_fcc(start: str, end: str, out: Path, page: int = 50_000) -> list[dict]:
    """FCC consumer complaints (US public data) with a caller ID number, start <= date_created < end."""
    got, offset = [], 0
    while True:
        q = {"$select": "caller_id_number,date_created,issue,state",
             "$where": f"caller_id_number != '' AND date_created >= '{start}' AND date_created < '{end}'",
             "$limit": str(page), "$offset": str(offset), "$order": "id"}
        req = urllib.request.Request(FCC_URL + "?" + urllib.parse.urlencode(q),
                                     headers={"User-Agent": "dropnet-research/0.1", "Accept": "application/json"})
        batch = json.loads(urllib.request.urlopen(req, timeout=120).read())
        got += batch
        if len(batch) < page:
            break
        offset += page
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt", encoding="utf-8") as f:
        json.dump(got, f)
    return got


def read_fcc(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def fcc_blocks(fcc_rows: list[dict]) -> dict[str, int]:
    c: Counter = Counter()
    for r in fcc_rows:
        d = re.sub(r"\D", "", r.get("caller_id_number") or "")
        if len(d) == 11 and d[0] == "1":
            d = d[1:]
        if len(d) == 10 and d[0] not in "01":
            c[d[:6]] += 1
    return dict(c)


def crosscheck(conn: relate.Connection, fcc: dict[str, int], top: int = 50, seeds: int = 20) -> dict:
    pools = pool_campaigns(conn, exclude_neighbor=True, limit=top)
    confirmed = [{"block": p["block"], "ftc_reports": p["reports"], "fcc_complaints": fcc[p["block"]]}
                 for p in pools if fcc.get(p["block"])]
    pool_set = {p["block"] for p in pool_campaigns(conn, exclude_neighbor=True)}
    candidates = sorted({r["b"] for r in rows(conn, """
        MATCH (r:Report)-[:FROM_NUMBER]->(:Number)-[:IN_BLOCK]->(b:Block) WHERE r.neighbor = false
        RETURN DISTINCT b.npa_nxx AS b""")} - pool_set)
    k = min(len(pools), len(candidates))
    rates = []
    for s in range(seeds):
        pick = random.Random(s).sample(candidates, k) if k else []
        rates.append(sum(1 for b in pick if fcc.get(b)) / k if k else 0.0)
    return {"pools_checked": len(pools), "pools_confirmed": len(confirmed),
            "pool_rate": round(len(confirmed) / len(pools), 3) if pools else 0.0,
            "random_rate": round(sum(rates) / len(rates), 3) if rates else 0.0,
            "random_blocks_per_draw": k, "seeds": seeds, "confirmed": confirmed}


def crosscheck_matched(conn: relate.Connection, fcc: dict[str, int], top: int = 50, reps: int = 200,
                       seed: int = 0) -> dict:
    """The FCC check with a fair control: flagged ranges against unflagged ranges that had the same number of FTC
    complaints and of distinct reported numbers, in the same area code (NPA) or, where an area code has no match, the
    same state. Mantel-Haenszel risk ratio of "the FCC also has a complaint about the range", with a 95% interval from
    resampling ranges within each stratum. Flagged ranges with no unflagged twin are left out and counted; that
    includes ranges busier than any unflagged range, so the top-`top` ranges of the old check are reported apart."""
    from .numbering import _bin
    pools = {p["block"] for p in pool_campaigns(conn, exclude_neighbor=True)}
    biggest = [p["block"] for p in pool_campaigns(conn, exclude_neighbor=True, limit=top)]
    stats = {r["b"]: r for r in rows(conn, """
        MATCH (r:Report)-[:FROM_NUMBER]->(n:Number)-[:IN_BLOCK]->(b:Block)
        RETURN b.npa_nxx AS b, count(r) AS reports, count(DISTINCT n) AS numbers""")}
    state = {r["b"]: r["st"] for r in rows(conn, """
        MATCH (b:Block)-[:IN_RATE_CENTER]->(rc:RateCenter) RETURN b.npa_nxx AS b, rc.state AS st""")}
    units = [{"block": b, "flagged": b in pools, "fcc": bool(fcc.get(b)),
              "level": (_bin(s["reports"], (1, 2, 3, 5, 10, 20, 50, 100)), _bin(s["numbers"], (1, 2, 3, 5, 10, 20)))}
             for b, s in sorted(stats.items())]

    def group(keyed):
        out: dict = {}
        for key, u in keyed:
            out.setdefault(key, ([], []))[0 if u["flagged"] else 1].append(u)
        return out

    def complete(groups):
        return {k for k, (a, b) in groups.items() if a and b}

    by_npa = group(((u["level"], "npa", u["block"][:3]), u) for u in units)
    npa_ok = complete(by_npa)
    rest = [u for k, g in by_npa.items() if k not in npa_ok for u in g[0] + g[1]]
    by_state = group(((u["level"], "state", state[u["block"]]), u) for u in rest if state.get(u["block"]))
    strata = {k: by_npa[k] for k in sorted(npa_ok)} | {k: by_state[k] for k in sorted(complete(by_state))}
    cells = [(sum(u["fcc"] for u in a), len(a), sum(u["fcc"] for u in b), len(b)) for a, b in strata.values()]

    def mh(cs):
        num = sum(x * n0 / (n1 + n0) for x, n1, y, n0 in cs)
        den = sum(y * n1 / (n1 + n0) for x, n1, y, n0 in cs)
        return num / den if den else None

    lift = mh(cells)
    rng = random.Random(seed)
    boot = []
    for _ in range(reps):
        sample = [(sum(rng.random() < x / n1 for _ in range(n1)), n1, sum(rng.random() < y / n0 for _ in range(n0)), n0)
                  for x, n1, y, n0 in cells]
        if (v := mh(sample)) is not None:
            boot.append(v)
    boot.sort()
    ci = [round(boot[int(0.025 * len(boot))], 2), round(boot[int(0.975 * len(boot)) - 1], 2)] if boot else None
    flagged_in = [u for a, _ in strata.values() for u in a]
    others_in = [u for _, b in strata.values() for u in b]
    matched_blocks = {u["block"] for u in flagged_in}

    def share(xs):
        return round(sum(u["fcc"] for u in xs) / len(xs), 3) if xs else None

    return {"flagged_ranges": len(pools), "flagged_compared": len(flagged_in), "unflagged_compared": len(others_in),
            "flagged_left_out": len(pools) - len(flagged_in), "strata": len(strata),
            "flagged_fcc_share": share(flagged_in), "unflagged_fcc_share": share(others_in),
            "matched_ratio": round(lift, 2) if lift else None, "matched_ratio_ci95": ci, "bootstrap_reps": reps,
            "top_checked": len(biggest), "top_with_a_match": sum(b in matched_blocks for b in biggest),
            "busiest_unflagged_reports": max((stats[b]["reports"] for b in stats if b not in pools), default=0),
            "quietest_top_reports": min((stats[b]["reports"] for b in biggest), default=0)}

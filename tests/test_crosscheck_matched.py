"""crosscheck_matched: flagged ranges against unflagged ranges with the same complaint and number counts."""
import relate

from dropnet.ftc import crosscheck
from dropnet.store import rows


def _graph(conn):
    """In area code 303, A and C are flagged (5 numbers, callers outside the consumer's area code); B and D have the
    same counts but every report is an area-code match, so they are not flagged. E is a flagged range far busier than
    any unflagged one: it has no twin."""
    def block(b, n_numbers, reports_per_number, neighbor):
        rows(conn, """UNWIND range(0, $k - 1) AS i UNWIND range(1, $r) AS j
                      MERGE (blk:Block {npa_nxx: $b})
                      MERGE (n:Number {number: $b + right('0000' + toString(i), 4)})
                      MERGE (n)-[:IN_BLOCK]->(blk)
                      CREATE (:Report {id: $b + '-' + toString(i) + '-' + toString(j), day: '2026-10-01',
                                       neighbor: $nb})-[:FROM_NUMBER]->(n)""",
             {"b": b, "k": n_numbers, "r": reports_per_number, "nb": neighbor})
    block("303100", 5, 1, False)   # A flagged
    block("303200", 5, 1, True)    # B unflagged twin
    block("303300", 5, 1, False)   # C flagged
    block("303400", 5, 1, True)    # D unflagged twin
    block("303900", 6, 50, False)  # E flagged, 300 reports


def test_matched_ratio_on_a_known_graph():
    with relate.connect(":memory:") as conn:
        _graph(conn)
        fcc = {"303100": 1, "303300": 2, "303400": 1, "303900": 7}  # A, C, D and E appear in FCC complaints
        r = crosscheck.crosscheck_matched(conn, fcc, top=1, reps=50)
    # one stratum (5 reports, 5 numbers, NPA 303): flagged 2 of 2 confirmed, unflagged 1 of 2 -> MH ratio 2.0
    assert (r["flagged_ranges"], r["flagged_compared"], r["unflagged_compared"], r["strata"]) == (3, 2, 2, 1)
    assert (r["flagged_fcc_share"], r["unflagged_fcc_share"], r["matched_ratio"]) == (1.0, 0.5, 2.0)
    lo, hi = r["matched_ratio_ci95"]
    assert lo <= 2.0 <= hi
    # E is the busiest flagged range: it has no unflagged twin, so the top-1 check cannot be matched
    assert r["flagged_left_out"] == 1 and r["top_checked"] == 1 and r["top_with_a_match"] == 0
    assert r["busiest_unflagged_reports"] == 5 and r["quietest_top_reports"] == 300

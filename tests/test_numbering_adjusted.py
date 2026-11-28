"""carrier_prior_adjusted: a holder that only looks predictive because its ranges already had more complaints."""
import relate

from dropnet.ftc import numbering
from dropnet.store import rows


def _graph(conn, with_rate_centers=False):
    """L holds 3 ranges, O holds 10; each has one range flagged before the split, so L leads (1/3 vs 1/10).

    Open ranges: L's two and four of O's had 3 numbers before the split and get 2 more after (flagged later);
    five of O's had 1 number and nothing after. The holder is confounded with the prior count: inside the
    '3 numbers' stratum both groups are flagged later every time, so the adjusted lift is exactly 1.
    """
    rows(conn, """UNWIND [['L', 3, ['303100', '303101', '303102']],
                          ['O', 10, ['303200', '303201', '303202', '303203', '303204', '303205', '303206', '303207',
                                     '303208', '303209']]] AS c
                  CREATE (g:CarrierGroup {name: c[0], codes_held: c[1]})
                  CREATE (x:Carrier {ocn: c[0] + '1', name: c[0], codes_held: c[1]})-[:PART_OF]->(g)
                  WITH x, c UNWIND c[2] AS blk
                  CREATE (:Block {npa_nxx: blk})-[:HELD_BY]->(x)""")
    if with_rate_centers:
        rows(conn, "MATCH (b:Block) CREATE (b)-[:IN_RATE_CENTER]->(:RateCenter {id: b.npa_nxx, state: 'CO'})")
    i = 0

    def report(number, day):
        nonlocal i
        i += 1
        rows(conn, """MATCH (b:Block {npa_nxx: substring($n, 0, 6)})
                      MERGE (n:Number {number: $n})-[:IN_BLOCK]->(b)
                      CREATE (:Report {id: $id, day: $d, neighbor: false})-[:FROM_NUMBER]->(n)""",
             {"n": number, "d": day, "id": f"R{i}"})

    for blk in ("303100", "303200"):  # flagged before the split
        for k in range(5):
            report(f"{blk}{k:04d}", "2026-10-01")
    for blk in ("303101", "303102", "303201", "303202", "303203", "303204"):  # 3 before, 2 after: flagged later
        for k in range(3):
            report(f"{blk}{k:04d}", "2026-10-01")
        for k in range(3, 5):
            report(f"{blk}{k:04d}", "2026-10-20")
    for blk in ("303205", "303206", "303207", "303208", "303209"):  # 1 before, never flagged
        report(f"{blk}0000", "2026-10-01")


def test_crude_lift_disappears_inside_matched_strata():
    with relate.connect(":memory:") as conn:
        _graph(conn)
        crude = numbering.carrier_prior(conn, "2026-10-10", top=1, min_held=1)
        adj = numbering.carrier_prior_adjusted(conn, "2026-10-10", top=1, min_held=1, reps=50, budgets=(3, 7))
    assert [x["carrier"] for x in crude["leaders"]] == ["L"]
    assert crude["lift"] == 2.3  # 2/2 vs 4/9 (rounded shares): looks predictive
    assert adj["open_ranges"] == 11
    assert (adj["compared_leader_ranges"], adj["compared_other_ranges"], adj["left_out_ranges"]) == (2, 4, 5)
    assert adj["strata"] == 1 and adj["strata_by_npa"] == 1
    assert adj["adjusted_lift"] == 1.0 and adj["adjusted_lift_ci95"] == [1.0, 1.0]
    # 7 reviewed: the six '3 numbers' ranges first, then one of the rest, with or without the holder
    assert adj["budget"][1] == {"reviewed": 7, "flagged_later_by_complaints_only": 6,
                                "flagged_later_with_holder_tiebreak": 6}


def test_ranges_without_a_matching_npa_stratum_fall_back_to_the_state():
    with relate.connect(":memory:") as conn:
        _graph(conn, with_rate_centers=True)
        # one of O's single-number ranges gets an L twin in another NPA, same bins, same state
        rows(conn, """MATCH (x:Carrier {ocn: 'L1'})
                      CREATE (b:Block {npa_nxx: '720100'})-[:HELD_BY]->(x),
                             (b)-[:IN_RATE_CENTER]->(:RateCenter {id: '720100', state: 'CO'})
                      CREATE (:Report {id: 'Rx', day: '2026-10-01', neighbor: false})
                             -[:FROM_NUMBER]->(:Number {number: '7201000000'})-[:IN_BLOCK]->(b)""")
        adj = numbering.carrier_prior_adjusted(conn, "2026-10-10", top=1, min_held=1, reps=20, budgets=(1,))
    assert adj["strata_by_npa"] == 1 and adj["strata_by_state"] == 1
    assert adj["left_out_ranges"] == 0 and adj["compared_ranges"] == 12

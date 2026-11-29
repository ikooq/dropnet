from dropnet import site, store
from dropnet.ftc import campaigns, load
from dropnet.ftc.live_agent_eval import sample
from tests.test_ftc_load import R
from tests.test_ftc_campaigns import g  # noqa: F401


def test_lookup_verdicts_match_assess_number(g, tmp_path):  # noqa: F811
    campaigns.write_campaigns(g)
    path = tmp_path / "c.rl"
    g.close()
    out = tmp_path / "lookup.txt"
    res = site.export_lookup(path, out)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# dropnet lookup v1")
    assert "B 866771 7 19" in lines  # the pool block, all of its reports
    conn = store.open_store(path, read_only=True)
    try:
        for line in lines[1:]:
            if line.startswith("B "):
                continue
            number, reports, code = line.split()
            a = campaigns.assess_number(conn, number)
            assert site.CODES[a["verdict"]] == code and a["reports"] == int(reports), line
    finally:
        conn.close()
    assert res["verdicts"]["likely_spoofed"] == 9 and res["pool_blocks"] == 1


def test_unflagged_lookup_can_count_only_numbers_with_eligible_reports(tmp_path):
    path = tmp_path / "c.rl"
    with store.open_store(path) as conn:
        load.load_reports(conn, [
            *[R(i, "7855700001", victim_npa="785") for i in range(3)],
            *[R(i, "7855700002", victim_npa="785" if i < 5 else "303") for i in range(3, 6)],
        ])
        campaigns.write_campaigns(conn)
    out = tmp_path / "lookup.txt"
    site.export_lookup(path, out)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].endswith(" | ineligible: 7855700001")
    assert lines[1:] == ["7855700001 3 r", "7855700002 3 r"]
    assert sorted(sample(out, {"r": 2})) == [("7855700001", "r"), ("7855700002", "r")]

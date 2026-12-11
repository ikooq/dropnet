import csv
import gzip
import json
from pathlib import Path

from dropnet import config, site, store
from dropnet.ftc import campaigns, early_warning, evaluate, load, numbering
from tests.test_ftc_load import R
from tests.test_hook import make


def test_export_site_data(tmp_path):
    out = tmp_path / "graph.json"
    data = site.export(make(tmp_path), out, eval_path=tmp_path / "missing.json", top=10, per_pool=3)
    on_disk = json.loads(out.read_text(encoding="utf-8"))
    assert on_disk == data
    wire_graph = json.loads(out.with_name("graph-browser.json").read_text(encoding="utf-8"))
    assert wire_graph["pools"][0]["nums"] == data["pools"][0]["nums"]
    preview = json.loads(out.with_name("numbering-preview.json").read_text(encoding="utf-8"))
    assert preview == data["numbering"]
    assert data["summary"]["reports"] == 31
    p = data["pools"][0]
    assert p["id"] == "POOL-866771" and len(p["nums"]) == 3
    assert p["numbers"] == 6  # the pool's total stays a number (stored as a node property in the browser)
    assert p["block"] == "866771"
    n = p["nums"][0]
    assert set(n) >= {"number", "reports", "states", "subjects", "verdict"}
    spoofed = [x for x in data["pools"][0]["nums"] if x["number"] == "3035550001"]
    assert not spoofed or spoofed[0]["verdict"] == "likely_spoofed"


def test_site_exports_the_historical_comparator_selection(tmp_path):
    snapshot = tmp_path / "ftc.rl"
    split = "2026-11-02"
    with store.open_store(snapshot) as conn:
        reports = [R(i, f"303555{i:04d}", victim_npa="303") for i in range(5)]
        reports += [R(10 + i, f"414555{i:04d}") for i in range(5)]
        reports += [R(20 + i, f"800555{i:04d}") for i in range(6)]
        reports += [R(30, "4145550004"), R(31, "4145550005", day=split),
                    R(32, "3035550005", day=split), R(33, "3035550006", day=split)]
        load.load_reports(conn, reports)
        evaluation = evaluate.holdout(conn, split)
    assert evaluation["naive_geographic"]["covered"] == 2
    assert evaluation["naive_geographic"]["block_rules"] == 1
    ev_path = tmp_path / "eval.json"
    ev_path.write_text(json.dumps(evaluation), encoding="utf-8")
    out = tmp_path / "site" / "graph.json"
    site.export(snapshot, out, eval_path=ev_path)
    with out.with_name(site.SIMPLE_RANKING).open(encoding="utf-8", newline="") as csv_file:
        assert list(csv.DictReader(csv_file)) == [
            {"rank": "1", "prefix": "303555", "distinct_training_numbers": "5", "training_filed_before": split}
        ]


def test_export_marks_spoofed_numbers(tmp_path):
    from dropnet import store
    from dropnet.ftc import campaigns, load
    from tests.test_ftc_load import R
    p = tmp_path / "s.rl"
    c = store.open_store(p)
    load.load_reports(c, [R(i, f"866771{i % 6:04d}", victim_npa="303") for i in range(30)]
                      + [R(99, "8667719999", victim_npa="866")])  # one spoofed-local call inside the pool block
    campaigns.write_campaigns(c, min_numbers=5)
    c.close()
    data = site.export(p, tmp_path / "g.json", eval_path=tmp_path / "x.json")
    v = {n["number"]: n["verdict"] for n in data["pools"][0]["nums"]}
    assert v["8667719999"] == "likely_spoofed" and v["8667710001"] == "pool"
    assert data["profile"] and "neighbor_share" in data["profile"][0]
    assert data["eval"] is None
    assert data["networks"] == []  # no pool network in this tiny fixture, but the key is always there


def test_site_files_exist():
    root = Path(__file__).resolve().parent.parent / "docs"
    html = (root / "index.html").read_text(encoding="utf-8")
    assert "data/graph.json" in (root / "app.js").read_text(encoding="utf-8")
    assert '"data/carriers.json?v=" + DATA_V' in (root / "app.js").read_text(encoding="utf-8")
    assert "Who holds flagged ranges" in html
    assert "<title>" in html


def test_public_graph_has_a_worker_and_independent_lookup():
    root = site.SITE_DATA.parent.parent
    app = (root / "app.js").read_text(encoding="utf-8")
    worker = (root / "graph-worker.js").read_text(encoding="utf-8")
    html = (root / "index.html").read_text(encoding="utf-8")
    assert 'new Worker(new URL("graph-worker.js' in app and 'get type()' in app and 'return "module"' in app
    assert 'worker.postMessage({ id, type, ...values })' in app
    assert "db.execute(" not in app
    assert 'new URL("./vendor/relate-wasm-1.0.1/relate.js", import.meta.url)' in worker and "db.execute(" in worker
    assert 'new URL("./vendor/cytoscape-3.30.2/cytoscape.min.js", import.meta.url)' in app
    assert 'id="engine" role="status">Loading the graph…' in html
    graph = json.loads(site.SITE_DATA.read_text(encoding="utf-8"))
    assert graph["caution"] in html.split('<template id="lookup-caution">', 1)[1]


def test_browser_graph_projection_preserves_the_graph_and_reduces_transfer(tmp_path):
    full_bytes = site.SITE_DATA.read_bytes()
    full = json.loads(full_bytes)
    site.write_browser_graph(tmp_path / "graph.json", full)
    wire = site.SITE_DATA.with_name("graph-browser.json")
    assert wire.stat().st_size < 1_040_000
    browser = json.loads(wire.read_bytes())
    assert browser == json.loads((tmp_path / wire.name).read_bytes())
    assert {k: v for k, v in browser.items() if k != "pools"} == {k: v for k, v in full.items() if k != "pools"}
    assert [p["id"] for p in browser["pools"]] == [p["id"] for p in full["pools"]]
    for original, projected in zip(full["pools"], browser["pools"]):
        assert projected == {k: v for k, v in original.items()
                             if k not in {"kind", "profile", "profile_vec", "victim_states"}}
    assert len(gzip.compress(wire.read_bytes())) < 0.2 * len(gzip.compress(full_bytes))


def test_public_demo_ships_the_browser_dependencies_with_their_licenses():
    vendor = site.SITE_DATA.parent.parent / "vendor"
    relate = vendor / "relate-wasm-1.0.1"
    cytoscape = vendor / "cytoscape-3.30.2"
    module = (relate / "relate.js").read_text(encoding="utf-8")
    opfs = "snippets/relate-wasm-1db7a39dcbf9937d/js/opfs.js"
    assert f"'./{opfs}'" in module and (relate / opfs).is_file()
    with (relate / "relate_bg.wasm").open("rb") as wasm:
        assert wasm.read(4) == b"\x00asm"
    binary = (relate / "relate_bg.wasm").read_bytes()
    gzip_asset = (relate / "relate_bg.wasm.gz").read_bytes()
    assert gzip.decompress(gzip_asset) == binary
    assert (relate / "relate_bg.wasm.br").stat().st_size < len(gzip_asset) < 0.4 * len(binary)
    assert "Apache License" in (relate / "LICENSE").read_text(encoding="utf-8")
    assert (cytoscape / "cytoscape.min.js").is_file()
    assert "The Cytoscape Consortium" in (cytoscape / "LICENSE").read_text(encoding="utf-8")


def test_fixed_lookup_preview_matches_full_index(tmp_path):
    lines = site.LOOKUP.read_text(encoding="utf-8").splitlines()
    preview_path = site.LOOKUP.with_name("lookup-preview.txt")
    checked_in = preview_path.read_text(encoding="utf-8").splitlines()
    site.write_lookup_preview(tmp_path / "lookup.txt", lines)
    assert checked_in == (tmp_path / preview_path.name).read_text(encoding="utf-8").splitlines()
    assert checked_in[0] == lines[0]
    assert "7719990716 3 p" in checked_in
    assert preview_path.stat().st_size < 16_384


def test_export_adds_numbering_walkthrough_below_top_cutoff(tmp_path):
    snapshot = tmp_path / "ftc.rl"
    with store.open_store(snapshot) as conn:
        load.load_reports(conn, [R(i, f"771999{716 + i:04d}") for i in range(5)]
                          + [R(i + 5, f"228333{i:04d}") for i in range(5)]
                          + [R(i + 10, f"217834{i:04d}") for i in range(7)]
                          + [R(17, "7719990716", victim_npa="771")])
        campaigns.write_campaigns(conn)
        store.rows(conn, """
            MATCH (sample:Block {npa_nxx: '771999'}), (peer:Block {npa_nxx: '228333'})
            CREATE (prefix:Carrier {ocn: '965H'})-[:PART_OF]->(:CarrierGroup {name: 'FRACTEL, LLC'}),
                   (sample)-[:HELD_BY]->(prefix), (peer)-[:HELD_BY]->(prefix),
                   (s:SubBlock {id: '7719990'})-[:PART_OF]->(sample),
                   (s)-[:ASSIGNED_TO]->(:Carrier {ocn: '850D'})-[:PART_OF]->(:CarrierGroup {name: 'ONVOY, LLC'})
        """)

    data = site.export(snapshot, tmp_path / "graph.json", eval_path=tmp_path / "missing.json", top=1)
    pools = {p["block"]: p for p in data["pools"]}
    assert set(pools) == {"217834", "228333", "771999"}
    assert pools["771999"]["all_reports"] == 6
    assert pools["771999"]["reports"] == 5
    assert pools["771999"]["flag_day"] == "2026-11-01"
    assert pools["771999"]["numbers_first_seen_after_flag"] == 0
    assert data["numbering"] == {
        "holders": [{"block": b, "ocn": "965H", "carrier": "FRACTEL, LLC"} for b in ("228333", "771999")],
        "subblocks": [{"subblock": "7719990", "block": "771999", "ocn": "850D", "carrier": "ONVOY, LLC"}],
        "flagged_totals_by_ocn": {"850D": 0, "965H": 2},
    }


def test_public_graph_slice_contains_sample_holder_and_fits_size_budget():
    path = site.SITE_DATA
    assert path.stat().st_size <= 2_793_212 + 225_000  # pre-queue graph plus the linked review examples
    graph = json.loads(path.read_text(encoding="utf-8"))
    numbering = graph["numbering"]
    preview = path.with_name("numbering-preview.json")
    assert preview.stat().st_size < 8_192
    assert json.loads(preview.read_text(encoding="utf-8")) == numbering
    assert {"block": "771999", "ocn": "965H", "carrier": "FRACTEL, LLC"} in numbering["holders"]
    assert {"subblock": "7719990", "block": "771999", "ocn": "850D", "carrier": "ONVOY, LLC"} in numbering["subblocks"]
    pool_blocks = {p["block"] for p in graph["pools"]}
    assert any(h["ocn"] == "965H" and h["block"] != "771999" and h["block"] in pool_blocks for h in numbering["holders"])
    assert all(h["block"] in pool_blocks for h in numbering["holders"])


def test_exported_flag_dates_and_ocn_coverage_match_the_full_snapshot():
    graph = json.loads(site.SITE_DATA.read_text(encoding="utf-8"))
    pools = {p["block"]: p for p in graph["pools"]}
    assert all(p.get("flag_day") and 0 <= p["numbers_first_seen_after_flag"] <= p["all_numbers"]
               for p in pools.values() if not p["toll_free"])
    assert all("flag_day" not in p for p in pools.values() if p["toll_free"])
    with store.open_store(config.DATA_DIR / "ftc.rl", read_only=True) as conn:
        for block in ("563777", "574888", "365826"):
            reports = store.rows(conn, """
                MATCH (:Block {npa_nxx: $block})<-[:IN_BLOCK]-(n:Number)<-[:FROM_NUMBER]-(r:Report)
                RETURN n.number AS n, r.day AS d, r.neighbor AS nb
            """, {"block": block})
            expected = early_warning.example([(r["n"], block, r["d"], bool(r["nb"])) for r in reports])
            assert expected is not None
            assert pools[block]["flag_day"] == expected["flag_day"]
            assert pools[block]["numbers_first_seen_after_flag"] == expected["numbers_after_flag"]
            assert pools[block]["all_numbers"] == expected["numbers"]
        full = store.rows(conn, """
            MATCH (:Carrier {ocn: '965H'})<-[:HELD_BY]-(b:Block)<-[:USES_BLOCK]-(:FtcCampaign {kind: 'pool'})
            RETURN DISTINCT b.npa_nxx AS block
        """)
    assignments = graph["numbering"]
    assert assignments["flagged_totals_by_ocn"]["965H"] == len(full) == 606
    assert assignments["flagged_totals_by_ocn"]["839J"] == 62
    assert sum(h["ocn"] == "965H" for h in assignments["holders"]) == 10
    with site.SITE_DATA.with_name("flagged-ranges-by-ocn.csv").open(encoding="utf-8", newline="") as csv_file:
        assert {r["range"] for r in csv.DictReader(csv_file) if r["ocn"] == "965H"} == {r["block"] for r in full}


def test_review_queue_links_have_real_pools_in_the_browser_graph():
    browser = json.loads(site.SITE_DATA.with_name("graph-browser.json").read_bytes())
    pools = {pool["id"]: pool for pool in browser["pools"]}
    linked = site.queue_graph_ids(site.QUEUE_REPLAY)
    assert {"POOL-283202", "POOL-510370"} <= linked <= pools.keys()
    assert "POOL-904533" not in linked
    assert all(pools[pool]["flag_day"] and pools[pool]["nums"] for pool in linked)


def test_public_holder_template_keeps_assignments_and_caution_together():
    docs = site.SITE_DATA.parent.parent
    html = (docs / "index.html").read_text(encoding="utf-8")
    panel = html.split('<template id="numbering-template">', 1)[1].split("</template>", 1)[0]
    assert "data-prefix-holder" in panel and "data-block-assignee" in panel
    assert 'class="caution">NANPA assignments are from November 27, 2026' in panel
    assert "the holder on a complaint date is unverified" in panel
    assert "The Cypher behind this" in panel
    assert "data-ocn-coverage" in panel and "data-full-ocn-list" in panel
    app = (docs / "app.js").read_text(encoding="utf-8")
    assert "${fmt(shown)} of ${fmt(data.flaggedTotalsByOcn[row.ocn])} shown" in app
    assert "Assignments on complaint dates are unverified" in app
    carriers = json.loads((docs / "data" / "carriers.json").read_text(encoding="utf-8"))
    assert carriers["caution"] == numbering.CAUTION


def test_public_demo_keeps_lookup_accessible_and_loads_font_locally():
    docs = site.SITE_DATA.parent.parent
    html = (docs / "index.html").read_text(encoding="utf-8")
    assert 'href="#num-in">Skip to number lookup</a>' in html
    assert '<label class="sr" for="num-in">' in html
    assert 'role="status" aria-live="polite" aria-atomic="true"' in html
    assert 'id="return-range" hidden>Back to checked range' in html
    assert 'id="return-lookup">Back to number result' in html
    assert 'role="img" aria-label="The 10,000 numbers of this range" aria-describedby="grid-cap"' in html
    assert 'href="data/archivo-latin.woff2" as="font"' in html
    assert "cytoscape.min.js" not in html  # the renderer loads when the graph is first opened
    assert (docs / "data" / "archivo-latin.woff2").read_bytes().startswith(b"wOF2")
    assert "SIL OPEN FONT LICENSE" in (docs / "data" / "archivo-LICENSE.txt").read_text(encoding="utf-8")


def test_export_carrier_ranking_and_caution(tmp_path):
    snapshot = tmp_path / "ftc.rl"
    with store.open_store(snapshot) as conn:
        load.load_reports(conn, [R(i, f"217834{i:04d}", victim_npa="303") for i in range(5)])
        campaigns.write_campaigns(conn)
        store.rows(conn, """
            MATCH (b:Block {npa_nxx: '217834'})
            SET b.state = 'IL'
            CREATE (b)-[:HELD_BY]->(:Carrier {ocn: '0001'})-[:PART_OF]->
                   (:CarrierGroup {name: 'Example Telecom', codes_held: 8})
        """)
    out = tmp_path / "demo" / "graph.json"
    site.export(snapshot, out, eval_path=tmp_path / "missing.json")
    result = json.loads(out.with_name("carriers.json").read_text(encoding="utf-8"))
    assert result == {
        "carriers": [{"carrier": "Example Telecom", "ranges_held": 8, "flagged": 1, "reports": 5,
                      "numbers": 5, "ocns": 1, "states": 1, "flagged_per_100_ranges": 12.5}],
        "caution": numbering.CAUTION,
    }

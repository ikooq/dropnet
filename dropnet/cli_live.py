"""CLI commands that touch the live store: serve, ingest, mcp."""
from __future__ import annotations

import argparse
import json

from . import config


def cmd_serve(a: argparse.Namespace) -> int:
    import uvicorn

    from .web.app import create_app
    ftc = config.DATA_DIR / "ftc.rl"
    if not ftc.exists():
        print(f"No graph at {ftc}. Run: python -m dropnet ftc-build --fetch")
        return 2
    url = f"http://{a.host}:{a.port}"
    # Printed by the app once it accepts connections. The graph itself loads on the first data request.
    uvicorn.run(create_app(reset=a.reset, ready_message=serve_message(url, ftc.stat().st_size)), host=a.host,
                port=a.port, log_level="warning")
    return 0


def serve_message(url: str, graph_bytes: int) -> str:
    """What `serve` prints: the page opens at once; the graph loads when it is first opened. Relate opens the file
    while holding Python's GIL, so the server does not respond during that load; the message says so."""
    return (f"Dropnet page: {url}. The graph ({graph_bytes / 1e6:.0f} MB) loads when you first open it: "
            f"about 10 seconds, during which the server does not respond.")


def cmd_ingest(a: argparse.Namespace) -> int:
    from . import ingest, store
    from .web.app import prepare_live
    prepare_live(config.SNAPSHOT_PATH, config.LIVE_PATH, reset=False)
    try:
        conn = store.open_store(config.LIVE_PATH)
    except Exception as e:  # the web server is the live store's writer
        print(f"Could not open the live store ({e}). If `dropnet serve` is running, use the web UI or POST /api/ingest.")
        return 2
    try:
        r = ingest.ingest_text(conn, a.text, region=a.region, amount_kzt=a.amount)
    except ValueError as e:
        print(e)
        return 2
    finally:
        conn.close()
    if a.json:
        print(json.dumps(r.to_json(), ensure_ascii=False, indent=2))
        return 0
    print(f"{r.complaint_id}: {r.status.upper()}" + (f" → {r.campaign_id}" if r.campaign_id else ""))
    if r.bridge_to:
        print(f"  also connects to {', '.join(r.bridge_to)}")
    if r.path_text:
        print(f"  evidence: {r.path_text}")
    for q in (r.evidence or {}).get("quotes", []):
        print(f"    «{q['quote']}» ({q['complaint']})")
    if r.status == "unlinked":
        for c in r.candidates[:3]:
            print(f"  closest script: {c['id']} score={c['score']} campaign={c['campaign']}")
    print(f"  extracted: {r.summary_en}")
    return 0


def cmd_mcp(a: argparse.Namespace) -> int:
    from .mcp_server import main
    return main()


def cmd_ftc_build(a: argparse.Namespace) -> int:
    from .ftc import build, fetch
    if a.fetch:
        build.require_relate_cli()
        paths = fetch.fetch(build.FTC_RAW)
        print(f"{len(paths)} FTC daily files in {build.FTC_RAW}")
    r = build.build()
    _print_eval(r)
    return 0


def _print_eval(r: dict) -> None:
    from .numfmt import pct
    b, d, allseen = r["baseline"], r["dropnet"], r["blocklist_all_seen"]
    print(f"\nReal FTC reports: train before {r['split_day']} ({r['train_reports']:,}) · test after "
          f"({r['test_reports']:,})")
    print(f"| rules | count | later-filed reports matched |\n|---|---:|---:|")
    print(f"| every number ever reported | {allseen['rules']:,} | {pct(allseen['coverage'])} |")
    print(f"| blocklist: numbers with ≥2 reports | {b['rules']:,} | {pct(b['coverage'])} |")
    g = r.get("dropnet_geographic")
    if g:
        print(f"| Dropnet: + {g['block_rules']:,} geographic pool blocks | {g['rules']:,} | {pct(g['coverage'])} |")
    naive = r.get("naive_geographic")
    if naive:
        print(f"| Naive: + {naive['block_rules']:,} geographic blocks ranked by distinct numbers | {naive['rules']:,} | {pct(naive['coverage'])} |")
    print(f"| Dropnet: + {d['block_rules']:,} pool blocks incl. toll-free | {d['rules']:,} | {pct(d['coverage'])} |")
    if naive and g and g["matches_per_million_numbers"] is not None:
        print(f"\nEqual geographic prefix budgets, matches per million possible numbers: "
              f"Dropnet {g['matches_per_million_numbers']:,.1f}, naive {naive['matches_per_million_numbers']:,.1f}.")
    print(f"\n{d['new_numbers_caught']:,} matching reports involved numbers not previously reported. Potential scope: rules cover up to "
          f"{d.get('numbers_blocked', 0) / 1e6:.1f} M numbers (blocklist: {b.get('numbers_blocked', b['rules']):,}); "
          f"risk: {d['spoofed_caught']:,} matching reports had matching caller and consumer area codes; this is not proof of spoofing.")


def cmd_check_claims(a: argparse.Namespace) -> int:
    from . import claims
    return claims.main(graph=a.graph, submission=a.submission)


def cmd_ftc_eval(a: argparse.Namespace) -> int:
    from . import store
    from .ftc import build, evaluate
    conn = store.open_store(build.FTC_STORE, read_only=True)
    try:
        days = [r["d"] for r in store.rows(conn, "MATCH (r:Report) RETURN DISTINCT r.day AS d")]
        _print_eval(evaluate.holdout(conn, a.split or build.split_day(days)))
    finally:
        conn.close()
    return 0


def cmd_ftc_numbering(a: argparse.Namespace) -> int:
    """NANPA carriers and rate centers -> data/nanpa/*.csv.gz -> written into data/ftc.rl."""
    import tempfile
    from pathlib import Path
    from . import store
    from .ftc import build, numbering
    if a.fetch:
        tmp = Path(tempfile.mkdtemp(prefix="dropnet-nanpa-"))
        codes = numbering.download(numbering.CODES_URL, tmp / "codes.zip")
        blocks = numbering.download(numbering.BLOCKS_URL, tmp / "blocks.zip")
        conn = store.open_store(build.FTC_STORE, read_only=True)
        try:
            ranges = {r["b"] for r in store.rows(conn, "MATCH (b:Block) RETURN b.npa_nxx AS b")}
            subs = {r["n"][:7] for r in store.rows(conn, "MATCH (n:Number) WHERE n.toll_free = false "
                                                       "RETURN n.number AS n")}
        finally:
            conn.close()
        print(f"extracted {numbering.extract(codes, blocks, ranges, subs)} into {numbering.NANPA_DIR}")
    if not a.eval_only:
        print(f"linked {build.augment(build.FTC_STORE, numbering.link)} into {build.FTC_STORE}")
    import json
    conn = store.open_store(build.FTC_STORE, read_only=True)
    try:
        ev = json.loads(build.EVAL_JSON.read_text(encoding="utf-8"))
        ev["carrier_prior"] = numbering.carrier_prior(conn, ev["split_day"])
        ev["carrier_prior_splits"] = [  # the same test from other start days and with more leaders
            {k: v for k, v in numbering.carrier_prior(conn, day, top=top).items() if k != "leaders"} | {"top": top}
            for day in ("2026-10-20", "2026-10-26", "2026-11-02", "2026-11-06") for top in (10, 25)]
        ev["carriers"] = numbering.carrier_ranking(conn, 25)
        # The same leaders, compared only with ranges that had the same complaint counts before the split, in the
        # same area code (or state): how much of carrier_prior's lift is the holder, not the earlier complaints.
        adjusted = {day: numbering.carrier_prior_adjusted(conn, day)
                    for day in ("2026-10-20", "2026-10-26", "2026-11-02", "2026-11-06")}
        ev["carrier_prior_adjusted"] = adjusted[ev["split_day"]] | {
            "splits": [{k: v for k, v in r.items() if k != "budget"} for r in adjusted.values()]}
    finally:
        conn.close()
    build.EVAL_JSON.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print(json.dumps(ev["carrier_prior"], indent=2))
    return 0


def cmd_hook(a: argparse.Namespace) -> int:
    from . import hook
    return hook.main(ftc_store=a.ftc)


def cmd_site(a: argparse.Namespace) -> int:
    from . import site
    d = site.export(top=a.top, queue_path=site.QUEUE_REPLAY)
    print(f"Wrote {site.SITE_DATA} ({len(d['pools'])} pools). Serve docs/ (GitHub Pages: branch, /docs).")
    print(f"Wrote {site.LOOKUP}: {site.export_lookup()}")
    print(f"Wrote date-quality index: {site.export_date_quality()}")
    return 0


def cmd_agent_eval(a: argparse.Namespace) -> int:
    from . import store
    from .ftc import agent_eval, build
    conn = store.open_store(build.FTC_STORE, read_only=True)
    try:
        r = agent_eval.run(conn, n=a.n, seed=a.seed)
    finally:
        conn.close()
    k = r["sampled"]
    print(f"{k:,} sampled reported numbers: {r['naive_blames_likely_spoofed']:,} meet the area-code-match "
          f"heuristic; {r['naive_dismisses_pool_members']:,} are single-report numbers in a pool. "
          f"These categories are heuristics, not verified spoofing or ownership. Verdicts: {r['verdicts']}")
    return 0


def cmd_vault(a: argparse.Namespace) -> int:
    from . import config, store
    from .ftc import build, vault
    conn = store.open_store(build.FTC_STORE, read_only=True)
    try:
        r = vault.export(conn, a.out or config.DATA_DIR / "vault", top=a.top)
    finally:
        conn.close()
    print(f"{r['pools']} pools, {r['networks']} networks -> {r['path']}  "
          f"(open: relate --snapshot-format markdown --markdown-body-properties text --database {r['path']})")
    return 0


def cmd_fcc_matched(a: argparse.Namespace) -> int:
    """Adds `fcc_crosscheck_matched` to data/ftc/eval.json; the original `fcc_crosscheck` is left as it is."""
    import json
    from . import config, store
    from .ftc import build, crosscheck
    fcc_files = sorted((config.DATA_DIR / "fcc").glob("*.json.gz"))
    if not fcc_files:
        print("No FCC complaint files in data/fcc.")
        return 1
    fcc = crosscheck.fcc_blocks([r for p in fcc_files for r in crosscheck.read_fcc(p)])
    conn = store.open_store(build.FTC_STORE, read_only=True)
    try:
        result = crosscheck.crosscheck_matched(conn, fcc)
    finally:
        conn.close()
    ev = json.loads(build.EVAL_JSON.read_text(encoding="utf-8"))
    ev["fcc_crosscheck_matched"] = result
    build.EVAL_JSON.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


def cmd_carrier(a: argparse.Namespace) -> int:
    from . import config, store
    from .ftc import build, carrier, crosscheck
    fcc_files = sorted((config.DATA_DIR / "fcc").glob("*.json.gz"))
    fcc = crosscheck.fcc_blocks([r for p in fcc_files for r in crosscheck.read_fcc(p)])
    conn = store.open_store(build.FTC_STORE, read_only=True)
    try:
        n = carrier.export_csv(conn, a.out, fcc=fcc, top=a.top)
    finally:
        conn.close()
    print(f"{n:,} ranges -> {a.out}" + (f" (FCC cross-check from {len(fcc_files)} file(s))" if fcc_files else ""))
    return 0


def cmd_relate_ext(a) -> int:
    from importlib.metadata import version

    from . import relate_ext
    from .ftc import build
    cli = build.relate_cli()
    if not cli:
        print(f"Install Relate CLI {version('relate-db')} to match the Python engine. See {build.RELATE_INSTALL_DOCS}")
        return 1
    print(relate_ext.install(cli))
    print("now: relate run dropnet-ftc --path data/ftc/raw -d ./ftc-graph")
    return 0


def cmd_robustness(a) -> int:
    import json
    from . import store
    from .ftc import build, robustness
    ev = json.loads(build.EVAL_JSON.read_text(encoding="utf-8"))
    conn = store.open_store(build.FTC_STORE, read_only=True)
    try:
        ev["robustness"] = robustness.run(conn, ev["split_day"])
    finally:
        conn.close()
    build.EVAL_JSON.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    r = ev["robustness"]
    print(json.dumps({k: r[k] for k in ("rolling_summary", "bootstrap", "ablations")}, indent=2))
    for t in r["thresholds"]:
        print(t)
    return 0


def cmd_live_agent(a) -> int:
    import json
    from .ftc import live_agent_eval
    r = live_agent_eval.run(model=a.model, seed=a.seed)
    print(json.dumps(r["score"], indent=2))
    return 0


def cmd_early_warning(a) -> int:
    import json
    from . import store
    from .ftc import build, early_warning, robustness
    conn = store.open_store(build.FTC_STORE, read_only=True)
    try:
        reports = robustness.load(conn)
    finally:
        conn.close()
    res = early_warning.replay(reports)
    res["example"] = early_warning.example(reports)
    ev = json.loads(build.EVAL_JSON.read_text(encoding="utf-8"))
    ev["early_warning"] = res
    build.EVAL_JSON.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


def register(sub) -> None:
    ew = sub.add_parser("ftc-early-warning", help="replay complaints day by day: how early do range rules fire?")
    ew.set_defaults(fn=cmd_early_warning)
    la = sub.add_parser("ftc-live-agent-eval", help="a real Claude Code agent, with and without Dropnet's MCP tool")
    la.add_argument("--model", default="haiku")
    la.add_argument("--seed", type=int, default=0)
    la.set_defaults(fn=cmd_live_agent)
    rb = sub.add_parser("ftc-robustness", help="rolling splits, bootstrap intervals, threshold sweep, ablations")
    rb.set_defaults(fn=cmd_robustness)
    rx = sub.add_parser("relate-ext", help="install Dropnet as a Relate extension: `relate run dropnet-ftc`")
    rx.set_defaults(fn=cmd_relate_ext)
    cc = sub.add_parser("carrier-csv", help="carrier-ready CSV of number ranges with evidence and the FCC cross-check")
    cc.add_argument("--out", default="data/ftc/ranges.csv")
    cc.add_argument("--top", type=int, default=None)
    cc.set_defaults(fn=cmd_carrier)
    vt = sub.add_parser("vault", help="export the top pools as a markdown vault Relate opens as a graph")
    vt.add_argument("--out")
    vt.add_argument("--top", type=int, default=50)
    vt.set_defaults(fn=cmd_vault)
    ae = sub.add_parser("ftc-agent-eval", help="naive agent vs Dropnet verdicts on random reported numbers")
    ae.add_argument("--n", type=int, default=1000)
    ae.add_argument("--seed", type=int, default=0)
    ae.set_defaults(fn=cmd_agent_eval)
    st = sub.add_parser("site", help="export the browser demo data (docs/data/graph.json) from data/ftc.rl")
    st.add_argument("--top", type=int, default=200)
    st.set_defaults(fn=cmd_site)
    hk = sub.add_parser("hook", help="Claude Code UserPromptSubmit hook: evidence + caution for phone numbers")
    hk.add_argument("--ftc", default=None, help="FTC store (default data/ftc.rl)")
    hk.set_defaults(fn=cmd_hook)
    fb = sub.add_parser("ftc-build", help="build data/ftc.rl from real FTC Do Not Call reports")
    fb.add_argument("--fetch", action="store_true", help="download the latest daily files from ftc.gov first")
    fb.set_defaults(fn=cmd_ftc_build)
    nb = sub.add_parser("ftc-numbering", help="add NANPA carriers, rate centers and 1,000-blocks to data/ftc.rl")
    nb.add_argument("--fetch", action="store_true", help="download the current NANPA files first (nanpa.com)")
    nb.add_argument("--eval-only", action="store_true",
                    help="skip rewriting data/ftc.rl; only record the carrier results in data/ftc/eval.json")
    nb.set_defaults(fn=cmd_ftc_numbering)
    fe = sub.add_parser("ftc-eval", help="temporal hold-out: blocklist vs Dropnet pool rules on real reports")
    fe.add_argument("--split", help="first test day, YYYY-MM-DD (default: 70%% of the days)")
    fe.set_defaults(fn=cmd_ftc_eval)
    fm = sub.add_parser("ftc-fcc-matched",
                        help="FCC cross-check against unflagged ranges with the same complaint counts and area code")
    fm.set_defaults(fn=cmd_fcc_matched)
    cc = sub.add_parser("check-claims", help="check the numbers in README, EVIDENCE, devpost and the diagram")
    cc.add_argument("--graph", action="store_true", help="also recount reports in data/ftc.rl")
    cc.add_argument("--submission", action="store_true", help="also fail on placeholders such as the video link")
    cc.set_defaults(fn=cmd_check_claims)

    s = sub.add_parser("serve", help="run the web UI + API on a working copy of data/ftc.rl")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--reset", action="store_true", help="start from a fresh copy of data/ftc.rl")
    s.set_defaults(fn=cmd_serve)

    i = sub.add_parser("ingest", help="add one complaint (Russian text) to the live store and show its links")
    i.add_argument("text")
    i.add_argument("--region")
    i.add_argument("--amount", type=int)
    i.add_argument("--json", action="store_true")
    i.set_defaults(fn=cmd_ingest)

    m = sub.add_parser("mcp", help="MCP server over stdio (proxies to a running `serve`, else reads the snapshot)")
    m.set_defaults(fn=cmd_mcp)

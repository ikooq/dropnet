"""Build data/ftc.rl from the FTC files: load -> campaigns -> compact single-file bundle -> evaluation report."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

from .. import config, store
from . import campaigns, evaluate, load, parse

FTC_RAW = config.DATA_DIR / "ftc" / "raw"
FTC_STORE = config.DATA_DIR / "ftc.rl"
EVAL_JSON = config.DATA_DIR / "ftc" / "eval.json"
RELATE_INSTALL_DOCS = "https://relatedb.ai/docs/get-started/install/"


def relate_cli() -> str | None:
    """Find a CLI with the same store format as the pinned Python engine."""
    # Directory ownership markers changed in 1.5, and newer releases can change the snapshot format.
    expected = f"Relate v{version('relate-db')}"
    candidates = [shutil.which("relate")]
    if local_app_data := os.environ.get("LOCALAPPDATA"):
        candidates.append(str(Path(local_app_data) / "Programs" / "relate" / "relate.exe"))
    for candidate in dict.fromkeys(Path(path) for path in candidates if path):
        if not candidate.is_file():
            continue
        try:
            probe = subprocess.run([str(candidate), "--version"], capture_output=True, text=True, timeout=5,
                                   env={**os.environ, "RELATE_TELEMETRY": "off"})
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0 and probe.stdout.splitlines()[:1] == [expected]:
            return str(candidate)
    return None


def require_relate_cli() -> str:
    cli = relate_cli()
    if cli is None:
        raise SystemExit(f"Install Relate CLI {version('relate-db')} to build or rewrite a .rl snapshot. "
                         f"See {RELATE_INSTALL_DOCS}")
    return cli


def split_day(days: list[str], train_share: float = 0.7) -> str:
    """First test day: 70 % of the distinct report days are training."""
    days = sorted(set(days))
    return days[int(len(days) * train_share)]


def compact(work: Path, out: Path, cli: str | None, log=print) -> Path:
    """Write the graph to the validated output path."""
    out.parent.mkdir(parents=True, exist_ok=True)
    if cli:  # a compact Parquet bundle: ~40 MB instead of ~150 MB, fits a git repo
        # Clone alongside the destination; preserve the old snapshot if cloning fails.
        with tempfile.TemporaryDirectory(prefix="dropnet-snapshot-", dir=out.parent) as staging:
            candidate = Path(staging) / out.name
            subprocess.run([cli, "clone", str(work), str(candidate), "--to-snapshot-format", "parquet"], check=True,
                           env={**os.environ, "RELATE_TELEMETRY": "off"}, capture_output=True)
            check = store.open_store(candidate, read_only=True)
            try:
                store.rows(check, "MATCH (r:Report) RETURN count(r) AS n")
            finally:
                check.close()
            os.replace(candidate, out)
    else:
        if out.exists():
            raise FileExistsError(f"Directory output already exists: {out}")
        log(f"Writing the graph as a directory store at {out}.")
        with tempfile.TemporaryDirectory(prefix="dropnet-directory-", dir=out.parent) as staging:
            candidate = Path(staging) / "graph"
            shutil.copytree(work, candidate)
            os.rename(candidate, out)
    return out


def build(out: Path = FTC_STORE, raw: Path = FTC_RAW, eval_path: Path = EVAL_JSON, log=print) -> dict:
    out = Path(out).resolve()
    raw = Path(raw).resolve()
    eval_path = Path(eval_path).resolve()
    if raw.is_relative_to(out) or eval_path.is_relative_to(out) or out.is_relative_to(raw):
        raise SystemExit("Choose a graph output path separate from the FTC inputs and evaluation report.")
    cli = require_relate_cli() if out.suffix.lower() == ".rl" else None
    if cli is None and out.exists():
        raise FileExistsError(f"Directory output already exists: {out}")
    t0 = time.perf_counter()
    reports = list(parse.read_reports(sorted(raw.glob("*.csv*"))))
    log(f"parsed {len(reports):,} reports")
    work = Path(tempfile.mkdtemp(prefix="dropnet-ftc-")) / "graph"
    conn = store.open_store(work)
    try:
        stats = load.load_reports(conn, reports)
        load.ensure_fulltext(conn)
        log(f"loaded {stats} in {time.perf_counter() - t0:.0f}s")
        n = campaigns.write_campaigns(conn)
        log(f"wrote {n:,} campaigns")
        from . import networks
        log(f"pool networks: {networks.link_pools(conn)}")
        from . import numbering
        if (numbering.NANPA_DIR / numbering.CODES_CSV).exists():  # carriers and rate centers from NANPA
            log(f"numbering: {numbering.link(conn)}")
        from . import semantic
        semantic.write_profiles(conn, log=log)  # text profiles + vectors (when fastembed is installed) for hybrid search
        result = evaluate.holdout(conn, split_day([r.created_day for r in reports]))
        result["profile"] = campaigns.spoofing_profile(conn)
    finally:
        conn.close()
    out = compact(work, out, cli, log=log)
    shutil.rmtree(work.parent, ignore_errors=True)
    result.update({"stats": stats, "campaigns": n, "seconds": round(time.perf_counter() - t0, 1),
                   "store_mb": round(out.stat().st_size / 1e6, 1) if out.is_file() else None,
                   "first_day": min(r.created_day for r in reports), "last_day": max(r.created_day for r in reports)})
    eval_path.parent.mkdir(parents=True, exist_ok=True)
    if eval_path.exists():  # keep the sections other commands wrote (controls, FCC, robustness, agent tests)
        try:
            old = json.loads(eval_path.read_text(encoding="utf-8"))
            result = {**{k: v for k, v in old.items() if k not in result}, **result}
        except json.JSONDecodeError:
            pass
    eval_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def augment(path: Path = FTC_STORE, step=None, log=print) -> dict:
    """Run `step(conn)` on a copy of an existing store, then write it back compacted. Needs the Relate CLI."""
    cli = require_relate_cli()
    work = Path(tempfile.mkdtemp(prefix="dropnet-augment-")) / "graph"
    subprocess.run([cli, "clone", str(path), str(work)], check=True, capture_output=True,
                   env={**os.environ, "RELATE_TELEMETRY": "off"})
    conn = store.open_store(work)
    try:
        result = step(conn)
    finally:
        conn.close()
    compact(work, Path(path), cli, log=log)
    shutil.rmtree(work.parent, ignore_errors=True)
    return result

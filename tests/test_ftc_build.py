import gzip
import json
import subprocess

import pytest

from dropnet import store
from dropnet.__main__ import main
from dropnet.ftc import build, fetch

HEADER = ("Company_Phone_Number,Created_Date,Violation_Date,Consumer_City,Consumer_State,Consumer_Area_Code,Subject,"
          "Recorded_Message_Or_Robocall\n")


def test_split_day():
    assert build.split_day(["2026-11-%02d" % i for i in range(1, 11)][::-1]) == "2026-11-08"


def test_relate_cli_requires_same_release_and_tries_windows_fallback(tmp_path, monkeypatch):
    old = tmp_path / "relate.exe"
    old.touch()
    bundled = tmp_path / "Programs" / "relate" / "relate.exe"
    bundled.parent.mkdir(parents=True)
    bundled.touch()
    releases = {str(old): "1.0.1", str(bundled): "1.5.0"}

    def probe(command, **kwargs):
        path, flag = command
        assert flag == "--version"
        return subprocess.CompletedProcess(command, 0, f"Relate v{releases[path]}\nLicense: Apache 2.0 (binary)\n")

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(build.shutil, "which", lambda _: str(old))
    monkeypatch.setattr(build, "version", lambda _: "1.5.0")
    monkeypatch.setattr(build.subprocess, "run", probe)
    assert build.relate_cli() == str(bundled)
    releases[str(bundled)] = "1.6.0"
    assert build.relate_cli() is None


@pytest.mark.parametrize("output_name", ["graph", "ftc.rl"])
def test_build_end_to_end(tmp_path, output_name):
    if output_name.endswith(".rl") and not build.relate_cli():
        pytest.skip("No Relate CLI matching relate-db")
    raw = tmp_path / "raw"
    raw.mkdir()
    lines = []
    for day in range(1, 10):
        for k in range(6):
            lines.append(f"866771{k:04d},2026-11-0{day} 10:00:00,2026-11-0{day} 09:00:00,Denver,Colorado,303,Other,Y")
    with gzip.open(raw / "DNC_Complaint_Numbers_2026-11-09.csv.gz", "wt", encoding="utf-8") as f:
        f.write(HEADER + "\n".join(lines) + "\n")
    out = tmp_path / output_name
    (tmp_path / "eval.json").write_text(json.dumps({"live_agent": {"kept": True}, "test_reports": -1}), encoding="utf-8")
    r = build.build(out=out, raw=raw, eval_path=tmp_path / "eval.json", log=lambda *_: None)
    assert r["stats"]["reports"] == 54 and r["campaigns"] >= 1
    assert r["dropnet"]["coverage"] >= r["baseline"]["coverage"]
    saved = json.loads((tmp_path / "eval.json").read_text(encoding="utf-8"))
    assert saved["test_reports"] == r["test_reports"]  # a fresh result wins
    assert saved["live_agent"] == {"kept": True}  # sections other commands wrote survive a rebuild
    conn = store.open_store(out, read_only=True)
    assert store.rows(conn, "MATCH (c:FtcCampaign {id: 'POOL-866771'}) RETURN c.numbers AS n")[0]["n"] == 6
    conn.close()


def test_snapshot_build_without_matching_cli_preserves_default_layout(tmp_path, monkeypatch):
    data = tmp_path / "data"
    raw = data / "ftc" / "raw"
    raw.mkdir(parents=True)
    archive = raw / "daily.csv.gz"
    archive.write_bytes(b"archive")
    snapshot = data / "ftc.rl"
    snapshot.write_bytes(b"original snapshot")
    evaluation = raw.parent / "eval.json"
    evaluation.write_bytes(b"original evaluation")
    monkeypatch.setattr(build, "relate_cli", lambda: None)
    monkeypatch.setattr(build.parse, "read_reports", lambda *_: pytest.fail("read started before CLI preflight"))

    with pytest.raises(SystemExit, match=r"Install Relate CLI .* to build or rewrite a \.rl snapshot"):
        build.build(out=snapshot, raw=raw, eval_path=evaluation)
    with pytest.raises(SystemExit, match="separate from the FTC inputs"):
        build.build(out=raw.parent, raw=raw, eval_path=evaluation)
    (tmp_path / "existing-graph").mkdir()
    with pytest.raises(FileExistsError, match="Directory output already exists"):
        build.build(out=tmp_path / "existing-graph", raw=raw, eval_path=evaluation)

    assert archive.read_bytes() == b"archive"
    assert snapshot.read_bytes() == b"original snapshot"
    assert evaluation.read_bytes() == b"original evaluation"


def test_ftc_build_fetch_checks_cli_before_downloading(monkeypatch):
    monkeypatch.setattr(build, "relate_cli", lambda: None)
    monkeypatch.setattr(fetch, "fetch", lambda *_: pytest.fail("download started before CLI preflight"))
    with pytest.raises(SystemExit, match="Install Relate CLI"):
        main(["ftc-build", "--fetch"])


def test_failed_clone_preserves_previous_snapshot(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    with gzip.open(raw / "sample.csv.gz", "wt", encoding="utf-8") as f:
        f.write(HEADER + "8667710001,2026-11-01,2026-11-01,Denver,Colorado,303,Other,Y\n")
    out = tmp_path / "ftc.rl"
    out.write_bytes(b"previous snapshot")
    monkeypatch.setattr(build, "relate_cli", lambda: "relate")
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "relate clone")
    monkeypatch.setattr(build.subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        build.build(out=out, raw=raw, eval_path=tmp_path / "eval.json", log=lambda *_: None)
    assert out.read_bytes() == b"previous snapshot"

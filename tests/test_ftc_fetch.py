import gzip
import io
import urllib.error

import pytest

from dropnet.ftc import fetch

PAGE = ('<a href="/sites/default/files/DNC_Complaint_Numbers_2026-11-13.csv">x</a>'
        '<a href="/sites/default/files/DNC_Complaint_Numbers_2026-11-12.csv">y</a>'
        '<a href="/sites/default/files/DNC_Complaint_Numbers_2026-11-13.csv">dup</a>')


def test_csv_links_sorted_unique():
    assert fetch.csv_links(PAGE) == [
        "https://www.ftc.gov/sites/default/files/DNC_Complaint_Numbers_2026-11-12.csv",
        "https://www.ftc.gov/sites/default/files/DNC_Complaint_Numbers_2026-11-13.csv"]


def test_fetch_downloads_gzips_and_skips_existing(tmp_path):
    calls = []

    def get(url):
        calls.append(url)
        return PAGE if url == fetch.INDEX_URL else "Company_Phone_Number,Created_Date\n7135550101,2026-11-12\n"

    paths = fetch.fetch(tmp_path, get=get)
    assert [p.name for p in paths] == ["DNC_Complaint_Numbers_2026-11-12.csv.gz",
                                       "DNC_Complaint_Numbers_2026-11-13.csv.gz"]
    assert gzip.open(paths[0], "rt").read().startswith("Company_Phone_Number")
    n = len(calls)
    fetch.fetch(tmp_path, get=get)
    assert len(calls) == n + 1  # only the index page again


def test_fetch_limits_days(tmp_path):
    get = lambda url: PAGE if url == fetch.INDEX_URL else "Company_Phone_Number,Created_Date\n7135550101,2026-11-12\n"
    assert len(fetch.fetch(tmp_path, days=1, get=get)) == 1


def test_failed_download_never_leaves_a_file_that_is_skipped(tmp_path):
    def fail(url):
        if url == fetch.INDEX_URL:
            return PAGE
        raise OSError("connection interrupted")

    with pytest.raises(OSError, match="interrupted"):
        fetch.fetch(tmp_path, get=fail)
    assert not list(tmp_path.glob("*.csv.gz"))
    fetch.fetch(tmp_path, get=lambda url: PAGE if url == fetch.INDEX_URL else
                "Company_Phone_Number,Created_Date\n7135550101,2026-11-12\n")
    assert len(list(tmp_path.glob("*.csv.gz"))) == 2


def test_corrupt_existing_file_is_replaced_and_snapshot_records_hashes(tmp_path):
    from datetime import datetime, timezone
    first = tmp_path / "DNC_Complaint_Numbers_2026-11-12.csv.gz"
    first.write_bytes(gzip.compress(b""))
    csv = "Company_Phone_Number,Created_Date\n7135550101,2026-11-12\n"
    snapshot = fetch.capture_snapshot(tmp_path, after="2026-11-11", through="2026-11-13",
                                      get=lambda url: PAGE if url == fetch.INDEX_URL else csv,
                                      now=datetime(2026, 11, 14, tzinfo=timezone.utc))
    assert gzip.decompress(first.read_bytes()).decode() == csv
    assert snapshot["selected_files"] == sorted(snapshot["file_sha256"])
    assert len(snapshot["selected_files"]) == 2
    assert snapshot["captured_at"] == "2026-11-14T00:00:00+00:00"
    assert len(snapshot["index_sha256"]) == 64
    assert gzip.decompress((tmp_path / snapshot["index_archive"]).read_bytes()).decode() == PAGE


def test_http_get_retries_transient_503():
    attempts = 0
    sleeps = []

    class _Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass

    def fake_urlopen(req, timeout=60):
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", {}, None)
        return _Resp(b"ok")

    assert fetch._http_get("https://example.com", retries=3, backoff=0.5,
                           urlopen=fake_urlopen, sleep=sleeps.append) == "ok"
    assert attempts == 3
    assert sleeps == [0.5, 1.0]


def test_http_get_does_not_retry_404():
    attempts = 0

    def fake_urlopen(req, timeout=60):
        nonlocal attempts
        attempts += 1
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

    with pytest.raises(urllib.error.HTTPError):
        fetch._http_get("https://example.com", retries=3, urlopen=fake_urlopen, sleep=lambda _: None)
    assert attempts == 1

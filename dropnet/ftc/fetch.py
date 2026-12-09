"""Download the FTC's daily Do Not Call complaint files (US public data) as gzip."""
from __future__ import annotations

import gzip
import csv
import hashlib
import io
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

INDEX_URL = "https://www.ftc.gov/policy-notices/open-government/data-sets/do-not-call-data"
BASE = "https://www.ftc.gov"
_LINK = re.compile(r"/sites/default/files/DNC_Complaint_Numbers_\d{4}-\d{2}-\d{2}\.csv")
_RETRY_STATUSES = {429, 502, 503, 504}


def _http_get(url: str, retries: int = 3, backoff: float = 1.0,
              urlopen: Callable = urllib.request.urlopen, sleep: Callable[[float], None] = time.sleep) -> str:
    # ftc.gov answers 404 to requests without an Accept header and can return transient 503s
    req = urllib.request.Request(url, headers={"User-Agent": "dropnet-research/0.1", "Accept": "text/html,text/csv,*/*"})
    for attempt in range(retries):
        try:
            with urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code not in _RETRY_STATUSES or attempt == retries - 1:
                raise
            sleep(backoff * (2 ** attempt))


def csv_links(page_html: str) -> list[str]:
    return sorted({BASE + m.group(0) for m in _LINK.finditer(page_html)})


def _csv_bytes(path: Path) -> bytes:
    """Read the whole gzip so a truncated body cannot pass a header-only check."""
    body = gzip.decompress(path.read_bytes())
    rows = csv.reader(io.StringIO(body.decode("utf-8")))
    header = next(rows, [])
    if "Company_Phone_Number" not in header or "Created_Date" not in header or not next(rows, None):
        raise ValueError(f"FTC CSV is empty or has an unexpected header: {path}")
    return body


def _download(url: str, path: Path, get: Callable[[str], str], refresh: bool = False) -> None:
    if path.exists() and not refresh:
        try:
            _csv_bytes(path)
            return
        except (OSError, EOFError, UnicodeError, ValueError):
            pass
    temporary = path.with_name(path.name + ".tmp")
    try:
        with gzip.open(temporary, "wt", encoding="utf-8", newline="") as f:
            f.write(get(url))
        _csv_bytes(temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def fetch(out_dir: Path, days: int | None = None, get: Callable[[str], str] = _http_get) -> list[Path]:
    """Download (once) the most recent `days` daily files listed on the FTC page; return all local paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    index_html = get(INDEX_URL)
    links = csv_links(index_html)
    if days:
        links = links[-days:]
    paths = []
    for url in links:
        p = out_dir / (url.rsplit("/", 1)[1] + ".gz")
        _download(url, p, get)
        paths.append(p)
    return paths


def capture_snapshot(out_dir: Path, after: str, through: str, get: Callable[[str], str] = _http_get,
                     now: datetime | None = None) -> dict:
    """Refresh and record the FTC index and exact bytes used for a cutoff snapshot.

    This proves local completeness relative to the observed index, not that the FTC
    has finished publishing or revising files. The operator must review the index.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    index_html = get(INDEX_URL)
    captured = now or datetime.now(timezone.utc)  # time the index was observed, before file downloads
    if captured.tzinfo is None:
        raise ValueError("snapshot time must have a timezone")
    links = csv_links(index_html)
    index_files = [url.rsplit("/", 1)[1] + ".gz" for url in links]
    selected = [(url, out_dir / name) for url, name in zip(links, index_files)
                if after < name.removeprefix("DNC_Complaint_Numbers_")[:10] <= through]
    if not selected:
        raise ValueError("FTC index has no files in the selected test window")
    hashes = {}
    for url, path in selected:
        _download(url, path, get, refresh=True)
        hashes[path.name] = hashlib.sha256(_csv_bytes(path)).hexdigest()
    snapshot = {"index_url": INDEX_URL, "index_sha256": hashlib.sha256(index_html.encode("utf-8")).hexdigest(),
                "index_archive": "source-index.html.gz",
                "captured_at": captured.isoformat(), "index_files": index_files,
                "selected_files": list(hashes), "file_sha256": hashes}
    archive = out_dir / snapshot["index_archive"]
    archive_tmp = archive.with_name(archive.name + ".tmp")
    try:
        archive_tmp.write_bytes(gzip.compress(index_html.encode("utf-8"), mtime=0))
        archive_tmp.replace(archive)
    finally:
        archive_tmp.unlink(missing_ok=True)
    target = out_dir / "source-snapshot.json"
    temporary = target.with_name(target.name + ".tmp")
    try:
        temporary.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return snapshot

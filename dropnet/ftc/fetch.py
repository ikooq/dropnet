"""Download the FTC's daily Do Not Call complaint files (US public data) as gzip."""
from __future__ import annotations

import gzip
import re
import time
import urllib.error
import urllib.request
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


def fetch(out_dir: Path, days: int | None = None, get: Callable[[str], str] = _http_get) -> list[Path]:
    """Download (once) the most recent `days` daily files listed on the FTC page; return all local paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = csv_links(get(INDEX_URL))
    if days:
        links = links[-days:]
    paths = []
    for url in links:
        p = out_dir / (url.rsplit("/", 1)[1] + ".gz")
        if not p.exists():
            with gzip.open(p, "wt", encoding="utf-8", newline="") as f:
                f.write(get(url))
        paths.append(p)
    return paths

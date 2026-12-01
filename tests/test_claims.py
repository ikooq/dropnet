import json
import shutil
from pathlib import Path

from dropnet import claims

ROOT = Path(__file__).resolve().parent.parent


def test_published_numbers_match_the_results():
    assert claims.check(ROOT) == []


def copy_project(tmp_path):
    prediction = [f"docs/prediction/{f}" for f in ("manifest.json", "numbers.txt", "ranges.txt", "seen_numbers.txt.gz")]
    for rel in [*claims.FILES.values(), "data/ftc/eval.json", "docs/data/graph.json", "docs/data/carriers.json",
                *prediction]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    return tmp_path


def test_a_changed_number_in_the_text_is_reported(tmp_path):
    root = copy_project(tmp_path)
    readme = root / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace("**Result:** 4.3% → 14.3%",
                                                                 "**Result:** 4.3% → 15.3%", 1), encoding="utf-8")
    problems = claims.check(root)
    assert any("README.md" in p and "says 15.3, data says 14.3" in p for p in problems)


def test_a_new_result_flags_every_stale_text(tmp_path):
    root = copy_project(tmp_path)
    ev_path = root / "data" / "ftc" / "eval.json"
    ev = json.loads(ev_path.read_text(encoding="utf-8"))
    ev["carrier_prior"]["lift"] = 3.9
    ev_path.write_text(json.dumps(ev), encoding="utf-8")
    stale = {p.split(":")[0] for p in claims.check(root) if "data says 3.9" in p}
    assert stale == {"README.md", "docs/EVIDENCE.md", "docs/devpost.md", "docs/img/architecture.svg"}


def test_a_missing_honest_comparison_is_reported(tmp_path):
    root = copy_project(tmp_path)
    readme = root / "README.md"
    text = readme.read_text(encoding="utf-8")
    # drop the sentence that states the tie with the simple ranking
    start = text.index("ranges picked simply by how many numbers")
    end = text.index("**14.3%**.", start) + len("**14.3%**.")
    readme.write_text(text[:start] + text[end:], encoding="utf-8")
    assert "README.md: missing 'equal budget (README)'" in claims.check(root)


def test_percentages_round_like_the_browser():
    from dropnet.numfmt import pct
    assert pct(0.0625) == "6.3%"     # JS (6.25).toFixed(1); Python's format gave 6.2%
    assert pct(0.0205) == "2.1%"     # 2.0500000000000003
    assert pct(0.1431) == "14.3%" and pct(0.1452) == "14.5%" and pct(0.0434) == "4.3%"
    assert pct(0.368, 0) == "37%" and pct(0.005, 0) == "1%"


def test_ftc_eval_prints_what_the_browser_shows():
    ev = json.loads((ROOT / "data/ftc/eval.json").read_text(encoding="utf-8"))
    demo = json.loads((ROOT / "docs/data/graph.json").read_text(encoding="utf-8"))
    assert claims.cli_vs_browser(ev, demo) == []
    demo["eval"]["blocklist_all_seen"]["coverage"] = 0.0675
    assert claims.cli_vs_browser(ev, demo) == ["ftc-eval prints 6.3% for blocklist_all_seen; the browser shows 6.8%"]


def test_a_changed_frozen_list_is_reported(tmp_path):
    root = copy_project(tmp_path)
    with (root / "docs/prediction/ranges.txt").open("a", encoding="utf-8", newline="\n") as f:
        f.write("415555\tgeographic\n")
    assert claims.check(root) == ["docs/prediction/ranges.txt: changed since it was frozen (manifest.json hash)"]


def forward_result(root, complete):
    result = {"complete": complete, "filed_after_freeze": {
        "shares": {"numbers_only": 0.0502, "numbers_and_geographic_ranges": 0.2101}, "lift_geographic": 4.19}}
    (root / "docs/prediction/result-2026-12-08.json").write_text(json.dumps(result), encoding="utf-8")


def test_a_published_dry_run_is_reported(tmp_path):
    root = copy_project(tmp_path)
    forward_result(root, complete=False)
    assert claims.check(root) == ["docs/prediction/result-2026-12-08.json: a dry run is published as the result"]


def test_a_published_result_must_be_stated_in_the_texts(tmp_path):
    import re
    root = copy_project(tmp_path)
    # After Dec 8 the real texts carry the real sentence; this test needs copies without it
    for f in ("README.md", "docs/EVIDENCE.md", "docs/devpost.md"):
        text = (root / f).read_text(encoding="utf-8")
        (root / f).write_text(re.sub(claims.FORWARD.pattern + r"\.?", "", text), encoding="utf-8")
    forward_result(root, complete=True)
    assert sorted(claims.check(root)) == [f"{f}: missing the forward-test result sentence"
                                          for f in ("README.md", "docs/EVIDENCE.md", "docs/devpost.md")]
    sentence = "Pre-registered forward test (result): 5.0% → 21.0% (4.19×)."
    for f in ("README.md", "docs/EVIDENCE.md", "docs/devpost.md"):
        (root / f).write_text((root / f).read_text(encoding="utf-8") + "\n" + sentence + "\n", encoding="utf-8")
    assert claims.check(root) == []
    readme = root / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace("(4.19×)", "(4.2×)"), encoding="utf-8")
    assert claims.check(root) == [
        "README.md: forward test says ('5.0', '21.0', '4.2'), docs/prediction/result-2026-12-08.json says "
        "('5.0', '21.0', '4.19')"]


def test_headlines_are_checked(tmp_path):
    root = copy_project(tmp_path)
    readme, devpost = root / "README.md", root / "docs/devpost.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace("ranking:\n14.5%", "ranking:\n15.5%"), encoding="utf-8")
    devpost.write_text(devpost.read_text(encoding="utf-8").replace("does as well (14.5%)", "does as well (16.5%)"),
                       encoding="utf-8")
    problems = claims.check(root)
    assert any(p.startswith("README.md:") and "'headline (README)' says 15.5, data says 14.5" in p for p in problems)
    assert any(p.startswith("docs/devpost.md:") and "says 16.5, data says 14.5" in p for p in problems)


def test_submission_mode_fails_on_the_video_placeholder(tmp_path):
    root = copy_project(tmp_path)
    assert claims.check(root) == []
    assert claims.check(root, submission=True, links=False) == [
        f"README.md:{next(i for i, line in enumerate((root / 'README.md').read_text(encoding='utf-8').splitlines(), 1) if 'VIDEO_LINK_BEFORE_SUBMITTING' in line)}: placeholder VIDEO_LINK_BEFORE_SUBMITTING not replaced",
        "docs/devpost.md:5: placeholder VIDEO_LINK_BEFORE_SUBMITTING not replaced"]
    readme = root / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace("VIDEO_LINK_BEFORE_SUBMITTING",
                                                                 "https://youtu.be/example"), encoding="utf-8")
    assert claims.check(root, submission=True, links=False) == [
        "docs/devpost.md:5: placeholder VIDEO_LINK_BEFORE_SUBMITTING not replaced"]
    devpost = root / "docs/devpost.md"
    devpost.write_text(devpost.read_text(encoding="utf-8").replace("VIDEO_LINK_BEFORE_SUBMITTING",
                                                                   "https://youtu.be/example"), encoding="utf-8")
    assert claims.check(root, submission=True, links=False) == []


def test_unmeasured_outcomes_are_reported(tmp_path):
    root = copy_project(tmp_path)
    devpost = root / "docs/devpost.md"
    devpost.write_text(devpost.read_text(encoding="utf-8") + "The range rule Stops fraud.", encoding="utf-8")
    problems = claims.check(root)
    assert len(problems) == 1 and problems[0].startswith("docs/devpost.md:")
    assert problems[0].endswith("unmeasured claim 'Stops fraud'")


def test_a_new_matched_holder_result_flags_every_stale_text(tmp_path):
    root = copy_project(tmp_path)
    ev_path = root / "data" / "ftc" / "eval.json"
    ev = json.loads(ev_path.read_text(encoding="utf-8"))
    ev["carrier_prior_adjusted"]["adjusted_lift"] = 1.5
    ev["carrier_prior_adjusted"]["splits"][0]["adjusted_lift"] = 9.99
    ev_path.write_text(json.dumps(ev), encoding="utf-8")
    problems = claims.check(root)
    stale = {p.split(":")[0] for p in problems if "data says 1.50" in p}
    assert stale == {"README.md", "docs/EVIDENCE.md", "docs/devpost.md", "docs/img/architecture.svg"}
    assert any("matched holder row 2026-10-20" in p for p in problems)


def test_real_docs_have_no_broken_local_links():
    texts = {k: (ROOT / f).read_text(encoding="utf-8") for k, f in claims.FILES.items()}
    assert claims.link_problems(ROOT, texts, online=False) == []


def test_link_check_reports_file_and_line_and_skips_comments_and_local_servers(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "EVIDENCE.md").write_text("# Evidence\n\n## Who holds flagged ranges\n", encoding="utf-8")
    (tmp_path / "docs" / "devpost.md").write_text("[ok](EVIDENCE.md#who-holds-flagged-ranges)\n", encoding="utf-8")
    readme = ("# Dropnet\n"
              "[ok](docs/EVIDENCE.md) [gone](docs/missing.md)\n"
              "[bad anchor](docs/EVIDENCE.md#nowhere) [demo](https://example.org/demo/#n=1)\n"
              "[again](https://example.org/demo/#early) [local](http://127.0.0.1:8000)\n"
              "<!-- [hidden](https://example.org/hidden) -->\n"
              "[dead](https://example.org/dead)\n")
    (tmp_path / "README.md").write_text(readme, encoding="utf-8")
    texts = {k: (tmp_path / claims.FILES[k]).read_text(encoding="utf-8") for k in claims.LINKED}
    calls = []

    def fetch(url):
        calls.append(url)
        return 404 if url.endswith("/dead") else 200
    problems = claims.link_problems(tmp_path, texts, online=True, fetch=fetch)
    assert problems == ["README.md:2: docs/missing.md does not exist",
                        "README.md:3: docs/EVIDENCE.md#nowhere has no heading #nowhere",
                        "README.md:6: https://example.org/dead answered 404"]
    assert calls == ["https://example.org/demo/", "https://example.org/dead"]  # once per URL, no comment, no localhost
    assert claims.link_problems(tmp_path, texts, online=False, fetch=fetch) == problems[:2]


def test_video_badge_is_not_a_link_until_the_video_exists():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if "VIDEO_LINK_BEFORE_SUBMITTING" in readme:
        line = next(x for x in readme.splitlines() if "VIDEO_LINK_BEFORE_SUBMITTING" in x)
        visible = claims.COMMENT.sub("", line)
        assert "Video" in visible and "](" in visible  # the badge image is there
        assert not visible.startswith("[") and visible.count("](") == 1  # ...but it is not wrapped in a link


def test_lines_quoted_from_the_demo_match_its_data(tmp_path):
    root = copy_project(tmp_path)
    assert claims.check(root) == []
    devpost = root / "docs/devpost.md"
    text = devpost.read_text(encoding="utf-8")
    devpost.write_text(text.replace("47 of 53 numbers", "48 of 53 numbers").replace("7 of 606 shown", "7 of 600 shown"),
                       encoding="utf-8")
    problems = claims.check(root)
    assert any("demo flag line for 771-999 says ('Oct 16', '48', '53')" in p for p in problems)
    assert any("demo holder line for OCN 965H says ('7', '600', '204', '6,091')" in p for p in problems)
    devpost.write_text(text.replace("Flagged on Oct 16", "flagged Oct 16"), encoding="utf-8")
    assert claims.check(root) == ["docs/devpost.md: missing the demo's flag line"]


def test_a_new_matched_fcc_result_flags_every_stale_text(tmp_path):
    root = copy_project(tmp_path)
    ev_path = root / "data" / "ftc" / "eval.json"
    ev = json.loads(ev_path.read_text(encoding="utf-8"))
    ev["fcc_crosscheck_matched"]["matched_ratio"] = 1.21
    ev_path.write_text(json.dumps(ev), encoding="utf-8")
    stale = {p.split(":")[0] for p in claims.check(root) if "data says 1.21" in p}
    assert stale == {"docs/EVIDENCE.md", "docs/devpost.md", "docs/img/architecture.svg"}

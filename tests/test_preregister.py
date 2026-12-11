import gzip
import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("preregister", Path(__file__).parents[1] / "scripts" / "preregister.py")
pre = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pre)

HEADER = ("Company_Phone_Number,Created_Date,Violation_Date,Consumer_City,Consumer_State,Consumer_Area_Code,Subject,"
          "Recorded_Message_Or_Robocall\n")


def write(folder: Path, day: str, rows: list[str]):
    folder.mkdir(parents=True, exist_ok=True)
    with gzip.open(folder / f"DNC_Complaint_Numbers_{day}.csv.gz", "wt", encoding="utf-8", newline="") as f:
        f.write(HEADER + "".join(r + "\n" for r in rows))


def row(number: str, day: str, consumer_npa: str = "212") -> str:
    return f"{number},{day} 10:00:00,{day} 09:00:00,Denver,Colorado,{consumer_npa},Other,Y"


def snapshot(test: Path, after: str, through: str = "2026-12-08"):
    files = sorted(p for p in test.glob("*.csv.gz") if after < pre._file_day(p) <= through)
    html = "".join(f'<a href="/sites/default/files/{p.name.removesuffix(".gz")}">file</a>' for p in files)
    (test / "source-index.html.gz").write_bytes(gzip.compress(html.encode(), mtime=0))
    data = {"index_url": "https://www.ftc.gov/policy-notices/open-government/data-sets/do-not-call-data",
            "index_archive": "source-index.html.gz", "index_sha256": hashlib.sha256(html.encode()).hexdigest(),
            "captured_at": "2026-12-09T05:01:00+00:00",
            "index_files": [p.name for p in files], "selected_files": [p.name for p in files],
            "file_sha256": {p.name: hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest() for p in files}}
    (test / "source-snapshot.json").write_text(json.dumps(data), encoding="utf-8")


def test_freeze_then_check_scores_only_later_files(tmp_path):
    train = tmp_path / "train"
    write(train, "2026-11-10", [row(f"303555{k:04d}", "2026-11-09") for k in range(6)])  # one range, 6 numbers
    write(train, "2026-11-11", [row("7205550000", "2026-11-10")] * 2)                  # one repeat number
    pred = tmp_path / "pred"
    m = pre.freeze([train], pred)
    assert m["training"]["last_file"] == "2026-11-11" and m["training"]["last_filing_day"] == "2026-11-10"
    assert m["frozen"]["geographic_ranges"] == 1 and m["frozen"]["numbers"] == 1

    test = tmp_path / "test"
    write(test, "2026-11-11", [row("3035559999", "2026-11-12")])  # not after the last training file: ignored
    write(test, "2026-11-13", [row("3035559998", "2026-11-12"), row("7205550000", "2026-11-12"),
                               row("4155550000", "2026-11-12"), row("3035550001", "2026-11-09")])
    r = pre.check(pred, test)
    assert r["test_files"] == ["DNC_Complaint_Numbers_2026-11-13.csv.gz"]
    s = r["filed_after_freeze"]
    assert s["complaints"] == 3  # the complaint filed on 2026-11-09 is not after the training cutoff
    assert s["hits"] == {"numbers_only": 1, "numbers_and_geographic_ranges": 2, "numbers_and_all_ranges": 2}
    assert s["never_seen_numbers"] == {"complaints": 2, "in_a_frozen_geographic_range": 1}


def test_check_refuses_changed_lists(tmp_path):
    write(tmp_path / "train", "2026-11-10", [row(f"303555{k:04d}", "2026-11-09") for k in range(6)])
    pred = tmp_path / "pred"
    pre.freeze([tmp_path / "train"], pred)
    with (pred / "ranges.txt").open("a", encoding="utf-8") as f:
        f.write("415555\tgeographic\n")
    with pytest.raises(SystemExit, match="changed"):
        pre.check(pred, tmp_path / "train")


def frozen_example(tmp_path):
    train = tmp_path / "train"
    write(train, "2026-11-10", [row(f"303555{k:04d}", "2026-11-09") for k in range(6)])
    write(train, "2026-11-11", [row("7205550000", "2026-11-10")] * 2)
    pred = tmp_path / "pred"
    pre.freeze([train], pred)
    test = tmp_path / "test"
    write(test, "2026-11-13", [row("3035559998", "2026-11-12"), row("7205550000", "2026-11-12"),
                               row("4155550000", "2026-11-12")])
    return pred, test


def test_check_computes_the_hypotheses_and_marks_a_dry_run(tmp_path):
    pred, test = frozen_example(tmp_path)
    r = pre.check(pred, test, today="2026-11-28")
    assert r["complete"] is False and r["available_on"] == "2026-12-08"
    h = {x["id"]: x for x in r["hypotheses"]}
    assert h["H1"]["value"] == 2.0 and h["H1"]["passed"] is True       # 2 of 3 vs 1 of 3: exactly 2x passes
    assert h["H3"]["value"] == 0.5 and h["H3"]["passed"] is True       # 1 of 2 never-seen numbers in a frozen range
    assert pre.check(pred, test, today="2026-12-08")["complete"] is False
    assert pre.check(pred, test, today="2026-12-09")["complete"] is False
    snapshot(test, "2026-11-11")
    assert pre.check(pred, test, today="2026-12-09")["complete"] is True


def test_check_ignores_files_after_the_fixed_date(tmp_path):
    pred, test = frozen_example(tmp_path)
    write(test, "2026-12-09", [row("3035559997", "2026-12-08")])
    r = pre.check(pred, test, today="2026-12-10")
    assert r["test_files"] == ["DNC_Complaint_Numbers_2026-11-13.csv.gz"]


def test_dry_run_cannot_write_into_the_prediction_folder(tmp_path):
    pred, test = frozen_example(tmp_path)
    dry = pre.check(pred, test, today="2026-12-08")
    with pytest.raises(SystemExit, match="refusing"):
        pre.write_outputs(dry, pred, pred)
    assert not list(pred.glob("result-*"))
    files = pre.write_outputs(dry, tmp_path / "scratch", pred)
    assert [f.name for f in files] == ["result-2026-12-08.json", "REPORT-2026-12-08.md"]
    assert "Dry run, not the pre-registered result" in files[1].read_text(encoding="utf-8")


def test_complete_run_writes_the_file_the_site_reads(tmp_path):
    pred, test = frozen_example(tmp_path)
    snapshot(test, "2026-11-11")
    final = pre.check(pred, test, today="2026-12-09")
    result_file, report_file = pre.write_outputs(final, pred, pred)
    data = json.loads(result_file.read_text(encoding="utf-8"))
    # docs/app.js reads these fields from prediction/result-2026-12-08.json
    for side in ("filed_after_freeze", "called_after_freeze"):
        assert {"complaints", "shares", "lift_geographic", "never_seen_numbers"} <= set(data[side])
    assert data["test_files_sha256"] == final["test_files_sha256"]
    assert "Dry run" not in report_file.read_text(encoding="utf-8") and "| H1:" in report_file.read_text(encoding="utf-8")
    pre.verify_published(pred, test)
    data["hypotheses"][0]["passed"] = False
    result_file.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SystemExit, match="differs from archived"):
        pre.verify_published(pred, test)


def test_post_hoc_control_uses_equal_prefix_budget_and_verified_cohorts(tmp_path):
    train, test, pred = (tmp_path / name for name in ("train", "test", "pred"))
    training_day = "2026-11-10"
    training_rows = [row(f"303555{k:04d}", training_day) for k in range(6)]
    for prefix in ("303111", "303222"):
        training_rows.extend(row(f"{prefix}{k:04d}", training_day, "303") for k in range(7))
    training_rows.extend(row(f"800555{k:04d}", training_day) for k in range(8))
    training_rows.extend([row("7205550000", training_day)] * 2)
    write(train, "2026-11-11", training_rows)
    pre.freeze([train], pred)
    manifest = pred / "manifest.json"
    m = json.loads(manifest.read_text(encoding="utf-8"))
    m["frozen_on"] = "2026-11-12"
    manifest.write_text(json.dumps(m), encoding="utf-8")

    write(test, "2026-11-13", [row("3035559999", "2026-11-12"), row("3031119999", "2026-11-12"),
                               row("7205550000", "2026-11-12")])
    write(test, "2026-11-14", [row("3031119998", "2026-11-13"), row("3032229999", "2026-11-13"),
                               row("8005559999", "2026-11-13")])
    snapshot(test, "2026-11-11")
    result = pre.check(pred, test, today="2026-12-09")
    files = pre.write_outputs(result, pred, pred)
    originals = [p.read_bytes() for p in files]

    comparison = pre.compare_naive(pred, test)
    assert comparison["analysis"].startswith("Post-hoc")
    assert comparison["range_budget_per_method"] == comparison["common_frozen_repeat_numbers"] == 1
    filed = comparison["cohorts"]["filed_after_freeze"]
    assert filed["complaints"] == 6 and filed["repeat_only_hits"] == 1
    assert filed["dropnet"]["hits"] == 2
    # The all-area-code-match prefix 303111 wins the distinct-number tie with 303222.
    # The toll-free prefix 800555 has more distinct numbers but cannot consume this geographic budget.
    assert filed["naive"] == {"hits": 3, "share": 0.5, "possible_numbers": 10_001,
                              "hits_per_million_possible_numbers": 300.0}
    strict = comparison["cohorts"]["filed_after_freeze_date"]
    assert strict["complaints"] == 3 and strict["dropnet"]["hits"] == 0 and strict["naive"]["hits"] == 1
    assert [p.read_bytes() for p in files] == originals


def test_training_selection_uses_only_manifest_files_and_preserves_equal_budget(tmp_path):
    train = tmp_path / "train"
    pred = tmp_path / "pred"
    day = "2026-11-10"
    rows = [row(f"303111{k:04d}", day) for k in range(6)]
    rows += [row(f"303222{k:04d}", day) for k in range(5)]
    rows += [row(f"303333{k:04d}", day, "303") for k in range(7)]
    rows += [row("3033330000", day), row("3033330000", day)]
    rows += [row(f"800555{k:04d}", day) for k in range(8)]
    write(train, "2026-11-11", rows)
    pre.freeze([train], pred)
    originals = {path.name: path.read_bytes() for path in pred.iterdir()}

    later = "2026-11-12"
    write(train, later, [row(f"404444{k:04d}", later) for k in range(20)])
    result = pre.training_selection(pred, [train])
    assert result["training_files"] == 1
    assert result["range_budget_per_method"] == 2
    assert result["selected_by_both"] == result["naive_only"] == result["dropnet_only"] == 1
    assert result["naive_selected_lost_when_area_code_matches_excluded"] == 1
    assert result["naive_selected_below_dropnet_minimum_without_matches"] == 1
    assert {path.name: path.read_bytes() for path in pred.iterdir()} == originals

    write(train, "2026-11-11", rows[:-1])
    with pytest.raises(SystemExit, match="Frozen training archive changed"):
        pre.training_selection(pred, [train])


def test_frozen_problems_reports_changed_and_missing_files(tmp_path):
    pred, _ = frozen_example(tmp_path)
    assert pre.frozen_problems(pred) == []
    (pred / "numbers.txt").write_text("1\n", encoding="utf-8")
    (pred / "seen_numbers.txt.gz").unlink()
    assert pre.frozen_problems(pred) == ["numbers.txt changed since it was frozen", "seen_numbers.txt.gz is missing"]


def test_the_published_prediction_folder_is_unchanged():
    assert pre.frozen_problems(Path(__file__).parents[1] / "docs" / "prediction") == []


def test_report_rounds_the_published_call_date_percentage_from_exact_counts():
    pred = Path(__file__).parents[1] / "docs" / "prediction"
    result = json.loads((pred / "result-2026-12-08.json").read_text(encoding="utf-8"))
    text = pre.report(result)
    assert "| 145,031 | 3.2% | 16.3% | 5.1694× |" in text
    assert text == (pred / "REPORT-2026-12-08.md").read_text(encoding="utf-8")


def test_strict_post_freeze_cohort_is_separate_and_does_not_change_the_verdicts(tmp_path):
    pred, test = frozen_example(tmp_path)
    write(test, "2026-11-14", [row("3035559996", "2026-11-13"), row("4155550001", "2026-11-13")])
    manifest = pred / "manifest.json"
    m = json.loads(manifest.read_text(encoding="utf-8"))
    m["frozen_on"] = "2026-11-12"  # frozen after the first test day: complaints filed on 11-12 are not "after the freeze"
    manifest.write_text(json.dumps(m), encoding="utf-8")
    r = pre.check(pred, test, today="2026-12-08")
    assert r["filed_after_freeze"]["complaints"] == 5        # pre-registered: filed after the training cutoff
    assert r["filed_after_freeze_date"]["complaints"] == 2   # secondary: filed after the freeze (11-13)
    assert r["hypotheses"] == pre.hypotheses(r["filed_after_freeze"], r["called_after_freeze"])
    text = pre.report(r)
    assert "Filed after the training cutoff (Nov 10)" in text
    assert "Called and filed after the training cutoff (Nov 10)" in text
    assert "a valid call date after Nov 10 and on or before its filing date" in text
    assert "Filed after the freeze (Nov 12), secondary" in text
    assert "Filed after the freeze |" not in text


def test_hypotheses_compare_unrounded_counts():
    filed = {"hits": {"numbers_only": 1000, "numbers_and_geographic_ranges": 1999},
             "lift_geographic": 2.0,
             "never_seen_numbers": {"complaints": 10, "in_a_frozen_geographic_range": 1}}
    called = {**filed, "hits": {"numbers_only": 1000, "numbers_and_geographic_ranges": 2000}}
    h = {item["id"]: item for item in pre.hypotheses(filed, called)}
    assert h["H1"]["passed"] is False and h["H1"]["value"] == 1.999
    assert h["H2"]["passed"] is True and h["H3"]["passed"] is True


def test_snapshot_missing_or_mismatched_blocks_published_output(tmp_path):
    pred, test = frozen_example(tmp_path)
    result = pre.check(pred, test, today="2026-12-09")
    assert result["complete"] is False
    with pytest.raises(SystemExit, match="refusing"):
        pre.write_outputs(result, pred, pred)
    snapshot(test, "2026-11-11")
    source = test / "source-snapshot.json"
    metadata = json.loads(source.read_text(encoding="utf-8"))
    metadata["file_sha256"][metadata["selected_files"][0]] = "0" * 64
    source.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(SystemExit, match="hash"):
        pre.check(pred, test, today="2026-12-09")


def test_actual_evaluation_rejects_a_partial_index(tmp_path):
    pred = Path(__file__).parents[1] / "docs/prediction"
    test = tmp_path / "test"
    write(test, "2026-11-20", [row("3035559997", "2026-11-20")])
    snapshot(test, "2026-11-19")
    with pytest.raises(SystemExit, match="missing an expected weekday"):
        pre.check(pred, test, today="2026-12-09")


def test_future_created_day_is_rejected(tmp_path):
    pred, test = frozen_example(tmp_path)
    write(test, "2026-12-08", [row("3035559997", "2026-12-09")])
    with pytest.raises(SystemExit, match="filing date"):
        pre.check(pred, test, today="2026-12-09")


def test_zero_baseline_does_not_publish_a_pending_verdict(tmp_path):
    pred, test = frozen_example(tmp_path)
    write(test, "2026-11-13", [row("4155550000", "2026-11-12")])
    snapshot(test, "2026-11-11")
    result = pre.check(pred, test, today="2026-12-09")
    assert result["hypotheses"][0]["passed"] is None
    with pytest.raises(SystemExit, match="not evaluable"):
        pre.write_outputs(result, pred, pred)

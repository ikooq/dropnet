"""The analyst-test kit: counterbalancing, marking answers against the key, and scoring fake sessions."""
import csv
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("study", ROOT / "scripts" / "study.py")
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)

KEY = {"tasks": [
    {"id": "T1", "set": "S1", "type": "range", "answer": {"flagged": False, "numbers": 5}, "range": "785570"},
    {"id": "T2", "set": "S1", "type": "holder", "range": "857477",
     "answer": {"ocn": "892D", "company": "ONVOY, LLC", "other_flagged_ranges": ["339255", "339330"]}},
    {"id": "T3", "set": "S1", "type": "timing", "range": "563777", "answer": {"flagged_before_most": True}},
    {"id": "T4", "set": "S2", "type": "range", "answer": {"flagged": True, "numbers": 53}, "range": "771999"},
    {"id": "T5", "set": "S2", "type": "holder", "range": "775438",
     "answer": {"ocn": "029F", "company": "ONVOY, LLC", "other_flagged_ranges": ["702905"]}},
    {"id": "T6", "set": "S2", "type": "timing", "range": "574888", "answer": {"flagged_before_most": False}},
]}


def test_schedule_counterbalances_sets_conditions_and_order():
    plans = [study.schedule(p) for p in range(1, 5)]
    for plan in plans:
        assert [x["condition"] for x in plan].count("A") == 3 and len(plan) == 6
        assert {x["set"] for x in plan if x["condition"] == "A"} != {x["set"] for x in plan if x["condition"] == "B"}
        assert sorted(x["type"] for x in plan[:3]) == sorted(study.TYPES)
    # over four participants: each set meets each condition twice, and each condition goes first twice
    pairs = [(x["set"], x["condition"]) for plan in plans for x in plan if x["type"] == "range"]
    assert sorted(pairs) == sorted([("S1", "A"), ("S2", "B")] * 2 + [("S2", "A"), ("S1", "B")] * 2)
    assert [plan[0]["condition"] for plan in plans] == ["A", "B", "A", "B"]
    # participant 5 starts the 4-order cycle again; the task rotation (period 3) differs, which only helps
    first, fifth = study.schedule(1), study.schedule(5)
    assert [(x["condition"], x["set"]) for x in fifth] == [(x["condition"], x["set"]) for x in first]


def test_answers_are_marked_against_the_key_and_tolerate_formatting():
    t = {x["id"]: x for x in KEY["tasks"]}
    assert study.correct(t["T1"], "no; 5") and study.correct(t["T1"], "No;5 numbers")
    assert not study.correct(t["T1"], "yes; 5") and not study.correct(t["T1"], "no; 6") and not study.correct(t["T1"], "")
    assert study.correct(t["T2"], "892D; Onvoy LLC - MA; 339-255")
    assert not study.correct(t["T2"], "892D; Onvoy; 857-477")       # its own range is not "another" range
    assert not study.correct(t["T2"], "029F; Onvoy; 339-255")       # wrong OCN
    assert study.correct(t["T3"], "Yes") and not study.correct(t["T3"], "no")


def _results(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["participant", "task", "condition", "start", "end", "answer", "confidence"])
        w.writeheader()
        w.writerows(rows)


def test_score_reports_accuracy_time_and_intervals_whatever_they_show(tmp_path):
    right = {"T1": "no; 5", "T2": "892D; ONVOY; 339-255", "T3": "yes", "T4": "yes; 53", "T5": "029F; ONVOY; 702-905",
             "T6": "no"}
    rows = []
    for p in (1, 2, 3, 4):
        for k, step in enumerate(study.schedule(p)):
            task = next(t for t in KEY["tasks"] if t["set"] == step["set"] and t["type"] == step["type"])
            fast = step["condition"] == "B"
            answer = right[task["id"]] if fast or step["type"] != "holder" else "dont know"  # A misses the holder
            start = 60 * k
            rows.append({"participant": f"P{p}", "task": task["id"], "condition": step["condition"],
                         "start": f"10:{start // 60:02d}:00", "end": f"10:{start // 60:02d}:{30 if fast else 50}",
                         "answer": answer, "confidence": "4" if fast else "3"})
    _results(tmp_path / "results.csv", rows)
    r = study.score(tmp_path / "results.csv", KEY, reps=300)
    assert r["participants"] == 4 and r["answers"] == 24
    assert round(r["by_condition"]["A"]["accuracy"], 3) == round(8 / 12, 3)
    assert r["by_condition"]["B"]["accuracy"] == 1.0
    assert r["by_condition"]["A"]["median_seconds"] == 50 and r["by_condition"]["B"]["median_seconds"] == 30
    assert r["accuracy_by_type"]["holder"] == {"A": 0.0, "B": 1.0}
    lo, hi = r["accuracy_difference_ci95"]
    assert lo <= round(1 - 8 / 12, 3) <= hi
    text = study.report(r)
    assert "4 participants" in text and "published whatever it shows" in text
    assert "points (bootstrap over participants)" in text


def test_a_worse_dropnet_is_reported_too(tmp_path):
    rows = [{"participant": "P1", "task": "T1", "condition": "A", "start": "10:00:00", "end": "10:00:20",
             "answer": "no; 5", "confidence": "4"},
            {"participant": "P1", "task": "T4", "condition": "B", "start": "10:01:00", "end": "10:02:30",
             "answer": "no; 2", "confidence": "2"}]
    _results(tmp_path / "results.csv", rows)
    r = study.score(tmp_path / "results.csv", KEY, reps=50)
    assert r["by_condition"]["accuracy_difference_B_minus_A"] == -1.0
    assert r["by_condition"]["time_ratio_B_over_A"] == 4.5


def test_demo_support_is_checked_against_the_demo_data(tmp_path):
    lookup = tmp_path / "lookup.txt"
    lookup.write_text("# dropnet lookup v1 2026-10-09 2026-11-12\nB 771999 53 77\n"
                      + "".join(f"771999{k:04d} 1 p\n" for k in range(53))
                      + "".join(f"785570{k:04d} 1 1\n" for k in range(5)), encoding="utf-8")
    demo = {"numbering": {"holders": [{"block": "857477", "ocn": "892D"}, {"block": "339255", "ocn": "892D"},
                                      {"block": "775438", "ocn": "029F"}]},
            "pools": [{"id": "POOL-563777", "flag_day": "2026-10-19", "numbers_first_seen_after_flag": 15},
                      {"id": "POOL-574888"}]}
    support = study.demo_support(demo, lookup, KEY["tasks"])
    assert support == {"T1": True, "T2": True, "T3": True, "T4": True, "T5": False, "T6": False}


def test_published_key_matches_the_published_tasks():
    key = json.loads((ROOT / "docs" / "study" / "key.json").read_text(encoding="utf-8"))
    tasks = (ROOT / "docs" / "study" / "TASKS.md").read_text(encoding="utf-8")
    assert [t["id"] for t in key["tasks"]] == ["T1", "T2", "T3", "T4", "T5", "T6"]
    assert sorted((t["set"], t["type"]) for t in key["tasks"]) == sorted(
        (s, t) for s in ("S1", "S2") for t in study.TYPES)
    for t in key["tasks"]:
        assert t["question"] in tasks
        assert json.dumps(t["answer"]) not in tasks  # the answers never reach the participants' sheet


def test_protocol_states_the_numbers_of_the_published_kit():
    key = json.loads((ROOT / "docs" / "study" / "key.json").read_text(encoding="utf-8"))
    protocol = (ROOT / "docs" / "study" / "PROTOCOL.md").read_text(encoding="utf-8")
    assert f"{key['export']['complaints']:,} FTC complaints" in protocol
    others = sorted(len(t["answer"]["other_flagged_ranges"]) for t in key["tasks"] if t["type"] == "holder")
    assert f"({others[0]} and {others[1]} other flagged ranges)" in protocol
    ranges = [t["answer"] for t in key["tasks"] if t["type"] == "range"]
    assert ranges[0] == ranges[1] or ranges[0]["flagged"] == ranges[1]["flagged"]
    with (ROOT / "docs" / "study" / "A-complaints.csv").open(encoding="utf-8") as f:
        assert sum(1 for _ in f) - 1 == key["export"]["complaints"] <= study.MAX_ROWS


def test_handout_has_the_definitions_but_no_task_or_answer():
    handout = (ROOT / "docs" / "study" / "HANDOUT.md").read_text(encoding="utf-8")
    key = json.loads((ROOT / "docs" / "study" / "key.json").read_text(encoding="utf-8"))
    flat = " ".join(handout.replace("*", "").split())
    assert "at least 5 different phone numbers" in flat and "first reported" in flat
    for t in key["tasks"]:
        assert t["range"] not in handout.replace("-", "")
        if "number" in t:
            assert t["number"] not in handout.replace("-", "")

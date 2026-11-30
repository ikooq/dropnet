"""A small analyst test: does Dropnet help people answer range questions faster and more accurately than a plain list
of complaints? See docs/study/PROTOCOL.md.

make:  pick 6 tasks (two of each type, matched in difficulty) with a fixed seed, compute the answers from the graph,
       write the participant tasks, the answer key, the complaint export for condition A and the holder table.
score: read the moderator's filled-in results CSV, mark each answer against the key, and write a table of accuracy
       and median time by condition with bootstrap intervals over participants. The result is written whatever it is.

    python scripts/study.py make  [--seed 7] [--out docs/study]
    python scripts/study.py score docs/study/results.csv [--out docs/study]
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_NUMBERS = 5          # Dropnet's rule: a range is flagged with 5 distinct numbers from non-matching area codes
MAX_ROWS = 50_000        # condition A export
TASK_LIMIT_SECONDS = 240
TYPES = ("range", "holder", "timing")
CONDITIONS = ("A", "B")
QUESTIONS = {
    "range": "Is the range (first six digits) of {number} flagged? How many different phone numbers from that range "
             "were reported in total?",
    "holder": "Which company holds the range of {number} (its OCN and name)? Name one other flagged range held by the "
              "same OCN.",
    "timing": "Range {range}: was it flagged before most of its numbers were first reported?",
}
FORMAT = {"range": "yes or no; a count, e.g. `yes; 53`", "holder": "OCN; company; one range, e.g. `965H; FRACTEL, "
          "LLC; 228-333`", "timing": "yes or no"}


# ---------------------------------------------------------------- facts from the graph

def _block_facts(conn, blocks: set[str]) -> dict:
    """Per range: distinct numbers, distinct eligible numbers (caller area code differs), and the flag timeline."""
    from dropnet.store import rows
    reports = rows(conn, """
        MATCH (r:Report)-[:FROM_NUMBER]->(n:Number)-[:IN_BLOCK]->(b:Block) WHERE b.npa_nxx IN $blocks
        RETURN b.npa_nxx AS b, n.number AS n, r.day AS d, r.neighbor AS nb""", {"blocks": sorted(blocks)})
    by = defaultdict(list)
    for r in reports:
        by[r["b"]].append((r["d"], r["n"], r["nb"]))
    out = {}
    for b, rs in by.items():
        rs.sort()
        distinct, flag, first_seen = set(), None, {}
        for day in sorted({d for d, _, _ in rs}):  # the same replay as dropnet.ftc.early_warning.example
            todays = [(n, nb) for d, n, nb in rs if d == day]
            for n, _ in todays:
                first_seen.setdefault(n, day)
            if flag is None:
                distinct |= {n for n, nb in todays if not nb}
                if len(distinct) >= MIN_NUMBERS:
                    flag = day
        eligible = {n for _, n, nb in rs if not nb}
        after = sum(d > flag for d in first_seen.values()) if flag else 0
        out[b] = {"numbers": len(first_seen), "eligible_numbers": len(eligible), "reports": len(rs),
                  "flagged": len(eligible) >= MIN_NUMBERS, "flag_day": flag,
                  "numbers_first_seen_after_flag": after,
                  "share_after_flag": round(after / len(first_seen), 3) if flag else None}
    return out


def _fmt_range(b: str) -> str:
    return f"{b[:3]}-{b[3:]}"


def pick_tasks(conn, demo: dict, seed: int) -> list[dict]:
    """Two tasks of each type, matched in difficulty, each answerable in both conditions."""
    from dropnet.store import rows
    from dropnet.ftc.parse import TOLL_FREE
    rng = random.Random(seed)
    tasks = []

    # range: numbers whose range is near the flag threshold (5-12 distinct numbers), one pair with the same status
    cand = rows(conn, """
        MATCH (n:Number)-[:IN_BLOCK]->(b:Block) WHERE n.toll_free = false
        WITH b, count(n) AS nums WHERE nums >= 5 AND nums <= 12
        RETURN b.npa_nxx AS b, nums ORDER BY b""")
    blocks = [c["b"] for c in cand]
    facts = _block_facts(conn, set(rng.sample(blocks, min(400, len(blocks)))))
    near = sorted(b for b, f in facts.items() if 3 <= f["eligible_numbers"] <= 7)
    status = rng.choice([True, False])
    same = [b for b in near if facts[b]["flagged"] == status]
    first = rng.choice(same)
    second = min((b for b in same if b != first), key=lambda b: (abs(facts[b]["numbers"] - facts[first]["numbers"]), b))
    for b in (first, second):
        number = rows(conn, "MATCH (n:Number)-[:IN_BLOCK]->(:Block {npa_nxx: $b}) RETURN n.number AS n ORDER BY n "
                            "LIMIT 1", {"b": b})[0]["n"]
        tasks.append({"type": "range", "number": number, "range": b,
                      "answer": {"flagged": facts[b]["flagged"], "numbers": facts[b]["numbers"]}})

    # holder: OCNs whose flagged ranges the demo slice shows at least two of; the demo lists only part of them, so
    # the task asks for ANY other flagged range with that OCN, which every correct listing satisfies
    shown = defaultdict(set)
    for h in demo["numbering"]["holders"]:
        shown[h["ocn"]].add(h["block"])
    full = defaultdict(set)
    company = {}
    for r in rows(conn, """MATCH (:FtcCampaign {kind: 'pool'})-[:USES_BLOCK]->(b:Block)-[:HELD_BY]->(c:Carrier)
                           -[:PART_OF]->(g:CarrierGroup) RETURN c.ocn AS o, g.name AS g, b.npa_nxx AS b"""):
        full[r["o"]].add(r["b"])
        company[r["o"]] = r["g"]
    ocns = sorted((o for o, s in shown.items() if len(s) >= 2 and len(full[o]) <= 30), key=lambda o: (len(full[o]), o))
    pair = ocns[:2] if len(ocns) >= 2 else None
    if not pair:
        raise SystemExit("No two holders with at least two flagged ranges in the demo slice")
    for o in pair:
        b = sorted(shown[o])[rng.randrange(len(shown[o]))]
        number = rows(conn, "MATCH (n:Number)-[:IN_BLOCK]->(:Block {npa_nxx: $b}) RETURN n.number AS n ORDER BY n "
                            "LIMIT 1", {"b": b})[0]["n"]
        tasks.append({"type": "holder", "number": number, "range": b, "ocn": o,
                      "answer": {"ocn": o, "company": company[o], "other_flagged_ranges": sorted(full[o] - {b})}})

    # timing: flagged geographic ranges in the demo, clearly on one side of 50%, matched on size
    demo_blocks = sorted(p["id"][5:] for p in demo["pools"] if p["id"][5:8] not in TOLL_FREE)
    tf = _block_facts(conn, set(demo_blocks))
    clear = [b for b in demo_blocks if tf.get(b, {}).get("flag_day") and
             (tf[b]["share_after_flag"] <= 0.35 or tf[b]["share_after_flag"] >= 0.65)]
    first = rng.choice(clear)
    second = min((b for b in clear if b != first),
                 key=lambda b: (abs(tf[b]["numbers"] - tf[first]["numbers"]), b))
    for b in (first, second):
        tasks.append({"type": "timing", "range": b,
                      "answer": {"flagged_before_most": tf[b]["share_after_flag"] > 0.5,
                                 "flag_day": tf[b]["flag_day"], "share_after_flag": tf[b]["share_after_flag"]}})

    # sets S1 / S2 each get one task of each type; ids T1..T6
    for k, i in enumerate(range(0, 6, 2)):
        swap = rng.random() < 0.5
        tasks[i]["set"], tasks[i + 1]["set"] = ("S2", "S1") if swap else ("S1", "S2")
    tasks.sort(key=lambda t: (t["set"], TYPES.index(t["type"])))
    for i, t in enumerate(tasks, 1):
        t["id"] = f"T{i}"
        t["question"] = QUESTIONS[t["type"]].format(number=_fmt_number(t.get("number", "")), range=_fmt_range(t["range"]))
        t["answer_format"] = FORMAT[t["type"]]
    return tasks


def _fmt_number(n: str) -> str:
    return f"{n[:3]}-{n[3:6]}-{n[6:]}" if n else ""


def schedule(participant: int) -> list[dict]:
    """Counterbalanced: which set goes with which condition, and which condition comes first, cycle over 4 orders;
    the three tasks inside a condition rotate."""
    k = (participant - 1) % 4
    set_for_a = "S1" if k in (0, 1) else "S2"
    first = "A" if k in (0, 2) else "B"
    plan = []
    for cond in (first, "B" if first == "A" else "A"):
        task_set = set_for_a if cond == "A" else ("S2" if set_for_a == "S1" else "S1")
        order = list(TYPES)
        rot = (participant - 1) % 3
        plan += [{"condition": cond, "set": task_set, "type": t} for t in order[rot:] + order[:rot]]
    return plan


# ---------------------------------------------------------------- exports for condition A

def export_a(conn, tasks: list[dict], out: Path, seed: int) -> dict:
    """Complaints for every task range, every flagged range of the task holders, and random other ranges as the
    surrounding noise, up to MAX_ROWS rows; plus the NANPA holder of every range in the file."""
    from dropnet.store import rows
    rng = random.Random(seed + 1)
    needed = {t["range"] for t in tasks}
    for t in tasks:
        if t["type"] == "holder":
            needed |= set(t["answer"]["other_flagged_ranges"])
    count = {r["b"]: r["n"] for r in rows(conn, """
        MATCH (:Report)-[:FROM_NUMBER]->(:Number)-[:IN_BLOCK]->(b:Block) RETURN b.npa_nxx AS b, count(*) AS n""")}
    total = sum(count.get(b, 0) for b in needed)
    others = sorted(set(count) - needed)
    rng.shuffle(others)
    blocks = set(needed)
    for b in others:
        if total + count[b] > MAX_ROWS:
            continue
        blocks.add(b)
        total += count[b]
        if total >= MAX_ROWS * 0.95:
            break
    complaints = rows(conn, """
        MATCH (r:Report)-[:FROM_NUMBER]->(n:Number)-[:IN_BLOCK]->(b:Block) WHERE b.npa_nxx IN $blocks
        OPTIONAL MATCH (r)-[:VICTIM_AREA]->(a:AreaCode)
        OPTIONAL MATCH (r)-[:VICTIM_IN]->(s:State)
        OPTIONAL MATCH (r)-[:ABOUT]->(j:Subject)
        RETURN n.number AS number, r.day AS created, r.violation_day AS violation, s.name AS state, a.npa AS area,
               j.label AS subject, r.id AS id
        ORDER BY created, id""", {"blocks": sorted(blocks)})
    out.mkdir(parents=True, exist_ok=True)
    with (out / "A-complaints.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Company_Phone_Number", "Created_Date", "Violation_Date", "Consumer_State", "Consumer_Area_Code",
                    "Subject"])
        for c in complaints:
            w.writerow([c["number"], c["created"], c["violation"], c["state"] or "", c["area"] or "",
                        c["subject"] or ""])
    holders = rows(conn, """
        MATCH (b:Block)-[:HELD_BY]->(c:Carrier)-[:PART_OF]->(g:CarrierGroup) WHERE b.npa_nxx IN $blocks
        RETURN b.npa_nxx AS b, c.ocn AS ocn, g.name AS company ORDER BY b""", {"blocks": sorted(blocks)})
    with (out / "A-holders.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["NPA_NXX", "OCN", "Company"])
        for h in holders:
            w.writerow([h["b"], h["ocn"], h["company"]])
    return {"complaints": len(complaints), "ranges": len(blocks), "holders": len(holders)}


def demo_support(demo: dict, lookup: Path, tasks: list[dict]) -> dict:
    """What the public demo can answer today, checked against its own data files."""
    blocks, nums = {}, defaultdict(int)
    for line in lookup.read_text(encoding="utf-8").splitlines():
        p = line.split()
        if not p or p[0].startswith("#"):
            continue
        if p[0] == "B":
            blocks[p[1]] = int(p[2])
        else:
            nums[p[0][:6]] += 1
    out = {}
    for t in tasks:
        if t["type"] == "range":
            shown = {"flagged": t["range"] in blocks, "numbers": nums[t["range"]]}
            out[t["id"]] = shown == t["answer"]
        elif t["type"] == "holder":
            listed = {h["block"] for h in demo["numbering"]["holders"] if h["ocn"] == t["answer"]["ocn"]} - {t["range"]}
            out[t["id"]] = bool(listed) and listed <= set(t["answer"]["other_flagged_ranges"])
        else:
            pool = next((p for p in demo["pools"] if p["id"] == f"POOL-{t['range']}"), {})
            out[t["id"]] = "flag_day" in pool and "numbers_first_seen_after_flag" in pool
    return out


def make(seed: int, out: Path) -> dict:
    from dropnet import store
    demo = json.loads((ROOT / "docs" / "data" / "graph.json").read_text(encoding="utf-8"))
    conn = store.open_store(ROOT / "data" / "ftc.rl", read_only=True)
    try:
        tasks = pick_tasks(conn, demo, seed)
        exported = export_a(conn, tasks, out, seed)
    finally:
        conn.close()
    support = demo_support(demo, ROOT / "docs" / "data" / "lookup.txt", tasks)
    key = {"seed": seed, "tasks": [{k: t[k] for k in ("id", "set", "type", "question", "answer", "range")} |
                                   ({"number": t["number"]} if "number" in t else {}) for t in tasks],
           "answerable_in_demo": support, "export": exported}
    (out / "key.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
    lines = ["# Tasks for participants", "",
             "Answer each task in the condition the moderator names. Write the answer in the format shown.", ""]
    for t in tasks:
        lines += [f"## {t['id']} ({t['set']})", "", t["question"], "", f"Answer format: {t['answer_format']}", ""]
    (out / "TASKS.md").write_text("\n".join(lines), encoding="utf-8")
    return key


# ---------------------------------------------------------------- scoring

def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _yes_no(answer: str) -> bool | None:
    return {"yes": True, "y": True, "true": True,
            "no": False, "n": False, "false": False}.get(_norm(answer))


def correct(task: dict, answer: str) -> bool:
    parts = [p.strip() for p in re.split(r"[;\n]", answer or "") if p.strip()]
    a = task["answer"]
    if task["type"] == "range":
        if len(parts) < 2:
            return False
        flagged = _yes_no(parts[0])
        digits = re.sub(r"\D", "", parts[1])
        return flagged == a["flagged"] and digits != "" and int(digits) == a["numbers"]
    if task["type"] == "holder":
        if len(parts) < 3:
            return False
        others = {re.sub(r"\D", "", x) for x in a["other_flagged_ranges"]}
        company = _norm(parts[1])
        company_ok = bool(company) and _norm(a["company"]).startswith(company[:6])
        return (_norm(parts[0]) == _norm(a["ocn"]) and company_ok and re.sub(r"\D", "", parts[2]) in others)
    return bool(parts) and _yes_no(parts[0]) == a["flagged_before_most"]


def _seconds(start: str, end: str) -> float:
    def s(x):
        h, m, sec = (int(v) for v in x.strip().split(":"))
        return h * 3600 + m * 60 + sec
    d = s(end) - s(start)
    return d + 86400 if d < 0 else d


def score(results: Path, key: dict, reps: int = 2000, seed: int = 0) -> dict:
    tasks = {t["id"]: t for t in key["tasks"]}
    with results.open(encoding="utf-8-sig", newline="") as csv_file:
        rows_ = list(csv.DictReader(csv_file))
    marked = []
    for r in rows_:
        t = tasks[r["task"].strip()]
        timeout = _norm(r["answer"] or "") == "timeout"
        marked.append({"participant": r["participant"].strip(), "task": t["id"], "type": t["type"],
                       "condition": r["condition"].strip().upper(), "correct": not timeout and correct(t, r["answer"]),
                       "seconds": TASK_LIMIT_SECONDS if timeout else _seconds(r["start"], r["end"]),
                       "confidence": int(r["confidence"])})
    people = sorted({m["participant"] for m in marked})

    def summary(sample: list[str]) -> dict:
        out = {}
        for c in CONDITIONS:
            ms = [m for p in sample for m in marked if m["participant"] == p and m["condition"] == c]
            out[c] = {"tasks": len(ms), "accuracy": sum(m["correct"] for m in ms) / len(ms) if ms else None,
                      "median_seconds": statistics.median(m["seconds"] for m in ms) if ms else None,
                      "mean_confidence": statistics.mean(m["confidence"] for m in ms) if ms else None}
        a, b = out["A"], out["B"]
        out["accuracy_difference_B_minus_A"] = (b["accuracy"] - a["accuracy"]
                                                if a["accuracy"] is not None and b["accuracy"] is not None else None)
        out["time_ratio_B_over_A"] = (b["median_seconds"] / a["median_seconds"]
                                      if a["median_seconds"] and b["median_seconds"] is not None else None)
        return out

    point = summary(people)
    rng = random.Random(seed)
    diffs, ratios = [], []
    for _ in range(reps):  # resample participants (each brings both conditions: a paired design)
        s = summary([rng.choice(people) for _ in people])
        if s["accuracy_difference_B_minus_A"] is not None:
            diffs.append(s["accuracy_difference_B_minus_A"])
        if s["time_ratio_B_over_A"] is not None:
            ratios.append(s["time_ratio_B_over_A"])

    def ci(xs):
        xs = sorted(xs)
        return [round(xs[int(0.025 * len(xs))], 3), round(xs[int(0.975 * len(xs)) - 1], 3)] if xs else None

    by_type = {}
    time_by_type = {}
    for task_type in TYPES:
        by_type[task_type] = {}
        time_by_type[task_type] = {}
        for condition in CONDITIONS:
            matches = [m for m in marked if m["type"] == task_type and m["condition"] == condition]
            by_type[task_type][condition] = round(sum(m["correct"] for m in matches) / len(matches), 3) if matches else None
            time_by_type[task_type][condition] = statistics.median(m["seconds"] for m in matches) if matches else None
    return {"participants": len(people), "answers": len(marked), "by_condition": point,
            "accuracy_difference_ci95": ci(diffs), "time_ratio_ci95": ci(ratios), "accuracy_by_type": by_type,
            "median_seconds_by_type": time_by_type, "answers_marked": marked}


def validate_sessions(marked: list[dict], key: dict) -> None:
    """Check that an aggregate report uses complete pairs under the recorded study design."""
    by_participant = defaultdict(list)
    for row in marked:
        by_participant[row["participant"]].append((row["task"], row["condition"]))
    if not 3 <= len(by_participant) <= 5:
        raise ValueError("The protocol requires 3 to 5 complete participant sessions.")
    task_ids = {(t["set"], t["type"]): t["id"] for t in key["tasks"]}
    timings_used = any(row["type"] == "timing" for row in marked)
    for participant, recorded in by_participant.items():
        if not re.fullmatch(r"P[1-8]", participant):
            raise ValueError(f"Unknown participant {participant}. Use the IDs in SHEET.md.")
        plan = schedule(int(participant[1:]))
        expected = [(task_ids[step["set"], step["type"]], step["condition"]) for step in plan
                    if timings_used or step["type"] != "timing"]
        if sorted(recorded) != sorted(expected):
            raise ValueError(f"{participant} has missing, duplicate or incorrectly assigned tasks. See SHEET.md.")


def _points(ci) -> str:
    """An accuracy-difference interval in percentage points, like the point value next to it."""
    return "n/a" if not ci else f"[{ci[0] * 100:+.0f}, {ci[1] * 100:+.0f}] points"


def report(result: dict) -> str:
    p = result["by_condition"]

    def f(x, pct=False):
        return "n/a" if x is None else (f"{x * 100:.0f}%" if pct else f"{x:.0f} s" if isinstance(x, float) else str(x))
    lines = ["# Analyst test: result", "",
             f"{result['participants']} participants, {result['answers']} answers. Condition A: a spreadsheet of FTC "
             f"complaints and a NANPA holder table. Condition B: the public Dropnet demo.", "",
             "| | A: complaint list | B: Dropnet |", "|---|---:|---:|",
             f"| Correct answers | {f(p['A']['accuracy'], True)} | {f(p['B']['accuracy'], True)} |",
             f"| Median time per task | {f(p['A']['median_seconds'])} | {f(p['B']['median_seconds'])} |",
             f"| Mean confidence (1-5) | {p['A']['mean_confidence'] and round(p['A']['mean_confidence'], 1)} | "
             f"{p['B']['mean_confidence'] and round(p['B']['mean_confidence'], 1)} |", ""]
    d, r = p["accuracy_difference_B_minus_A"], p["time_ratio_B_over_A"]
    lines += [f"Accuracy difference B - A: {'n/a' if d is None else f'{d * 100:+.0f} points'}, 95% interval "
              f"{_points(result['accuracy_difference_ci95'])} (bootstrap over participants).",
              f"Median time B / A: {'n/a' if r is None else f'{r:.2f}'}, 95% interval {result['time_ratio_ci95']}.", "",
              "| Task type | Correct in A | Correct in B | Median time in A | Median time in B |",
              "|---|---:|---:|---:|---:|"]
    for task_type in TYPES:
        accuracy = result["accuracy_by_type"][task_type]
        seconds = result["median_seconds_by_type"][task_type]
        lines.append(f"| {task_type.title()} | {f(accuracy['A'], True)} | {f(accuracy['B'], True)} | "
                     f"{f(seconds['A'])} | {f(seconds['B'])} |")
    if all(value is None for value in result["median_seconds_by_type"]["timing"].values()):
        lines += ["", "The timing tasks were omitted from both conditions."]
    lines += ["", "The task breakdown is descriptive. The intervals above cover all tasks together.", "",
              "With this few participants the intervals are wide; read them before the point values. The result is "
              "published whatever it shows.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make"); m.add_argument("--seed", type=int, default=7)
    m.add_argument("--out", type=Path, default=ROOT / "docs" / "study")
    s = sub.add_parser("score"); s.add_argument("results", type=Path)
    s.add_argument("--out", type=Path, default=ROOT / "docs" / "study")
    a = ap.parse_args()
    if a.cmd == "make":
        k = make(a.seed, a.out)
        print(json.dumps({"tasks": [(t["id"], t["set"], t["type"]) for t in k["tasks"]],
                          "answerable_in_demo": k["answerable_in_demo"], "export": k["export"]}, indent=1))
    else:
        key = json.loads((a.out / "key.json").read_text(encoding="utf-8"))
        res = score(a.results, key)
        try:
            validate_sessions(res["answers_marked"], key)
        except ValueError as error:
            s.error(str(error))
        (a.out / "RESULTS.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        (a.out / "RESULTS.md").write_text(report(res), encoding="utf-8")
        print(report(res))

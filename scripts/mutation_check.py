"""故意把关键代码改坏，一处一处来，看测试会不会变红。没变红的就是测试漏了。

    python scripts/mutation_check.py [最多跑几秒]   # 跑（断了接着跑），结果进 results/mutation_check.json
    python scripts/mutation_check.py --check        # 只抽几处跑一遍，和存档对一下（CI 用）

每一处先跑最该发现它的那个测试文件，没发现再跑全部。改坏的是复制出来的一份，不动原来的文件。
开始之前先跑一遍没改坏的，全过才往下走，不然“变红”说明不了什么。
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from _path import ROOT

OUT = ROOT / "results/mutation_check.json"
# (文件, 原来的, 改坏的, 最该发现它的测试)
MUTANTS = [
    ("cooling/load.py", 'WHERE ts IS NOT NULL AND kw IS NOT NULL', 'WHERE ts IS NOT NULL', "load"),
    ("cooling/load.py", 'count(ts), count(*) - count(ts)', 'count(ts), 0', "load"),
    ("cooling/load.py", 'coalesce({p}, 0)', '{p}', "load"),
    ("cooling/load.py", 'if con.execute("SELECT 1 FROM load_log WHERE file = ?", [path.name]).fetchone():', 'if False:', "load"),
    ("cooling/load.py", 'raise ValueError(f"{path} 有不认识的列：{name}")', 'continue', "load"),
    ("sql/01_main_unit.sql", 'ORDER BY kwh DESC) = 1', 'ORDER BY kwh) = 1', "events"),
    ("sql/01_main_unit.sql", 'high_kw / 4', 'high_kw / 40', "events"),
    ("sql/02_run.sql", 'AND ts = lag(ts) OVER w + INTERVAL 1 MINUTE', '', "events"),
    ("sql/03_morning_start.sql", 'off_minutes >= 180', 'off_minutes >= 20', "events"),
    ("sql/03_morning_start.sql", 'isodow(first_ts) <= 5', 'isodow(first_ts) <= 4', "events"),
    ("sql/04_lunch_restart.sql", 'off_minutes BETWEEN 20 AND 150', 'off_minutes BETWEEN 10 AND 150', "events"),
    ("sql/05_cooldown.sql", 'k >= 0 AND temp <= 25', 'k >= 0 AND temp < 25', "events"),
    ("sql/05_cooldown.sql", 'k >= 0 AND temp <= 25), 999', 'k >= 0 AND temp <= 25), 60', "events"),
    ("sql/05_cooldown.sql", 'median(temp) FILTER (j BETWEEN -4 AND 0)', 'median(temp) FILTER (k BETWEEN -4 AND 0)', "events"),
    ("sql/06_recent_pace.sql", 'w AS (PARTITION BY kind, area ORDER BY start_ts ROWS BETWEEN $recent PRECEDING AND 1 PRECEDING)', 'w AS (PARTITION BY kind, area ORDER BY start_ts ROWS BETWEEN $recent PRECEDING AND CURRENT ROW)', "events"),
    ("sql/06_recent_pace.sql", 'need <= 60 AND temp_known > $target AS ok', 'temp_known > $target AS ok', "events"),
    ("sql/06_recent_pace.sql", '>= 5 THEN', '>= 1 THEN', "events"),
    ("cooling/events.py", 'if kind == "午休" and not exam and last_day >= EXAM[0]:', 'if False:', "events"),
    ("cooling/events.py", 'e["comp_after"] > MAX_COMP_AFTER', 'e["comp_after"] > 60', "events"),
    ("cooling/events.py", 'e["temp_start"] is None or', '', "events"),
    ("cooling/events.py", 'WHERE dropped IS NULL', '', "events"),
    ("cooling/events.py", "start_ts - INTERVAL 15 MINUTE", "start_ts - INTERVAL 1 MINUTE", "events"),
    ("cooling/methods.py", 'round(max(0.0, reading - target) * pace, 2)', 'round((reading - target) * pace, 2)', "methods"),
    ("cooling/methods.py", 'return round(reading, 1), round(', 'return round(reading, 2), round(', "methods"),
    ("cooling/methods.py", 'short[max(0, math.ceil(share * len(short) - 1e-9) - 1)]', 'short[max(0, math.floor(share * len(short)) - 2)]', "methods"),
    ("cooling/methods.py", 'usable = [e for e in adjust if cooled(e)]', 'usable = list(adjust)', "methods"),
    ("cooling/methods.py", 'usable = [e for e in adjust if cooled(e)]', 'usable = [e for e in test if cooled(e)]', "methods"),
    ("cooling/methods.py", 'margins.get(e["area"], everyone) + spare', 'everyone + spare', "methods"),
    ("cooling/methods.py", 'margins.get(e["area"], everyone) + spare', 'margins.get(e["area"], everyone)', "methods"),
    ("cooling/methods.py", 'min(MAX_LEAD, max(0, g +', 'min(999, max(0, g +', "methods"),
    ("cooling/methods.py", 'fallback, target, "usual_known"', 'fallback, target, "temp_known"', "methods"),
    ("cooling/methods.py", 'model.fit(tree_inputs(learn, areas, fallback, target), [min(e["need"], MAX_LEAD) for e in learn])', 'model.fit(tree_inputs(learn, areas, fallback, target), [0 for e in learn])', "evaluate"),
    ("cooling/evaluate.py", 'e["need"] <= x for e, x in ok', 'e["need"] < x for e, x in ok', "evaluate"),
    ("cooling/evaluate.py", 'ok = [(e, x) for e, x in zip(test, lead) if cooled(e)]\n    by_area', 'ok = list(zip(test, lead))\n    by_area', "evaluate"),
    ("cooling/evaluate.py", 'if v["n"] >= MIN_AREA_COUNT', 'if v["n"] >= 1', "evaluate"),
    ("cooling/evaluate.py", 'e["day"] < learn_end', 'e["day"] <= learn_end', "evaluate"),
    ("cooling/evaluate.py", 'total[e["day"]] += a - b', 'total[id(e)] += a - b', "evaluate"),
    ("cooling/evaluate.py", '"区间不含 0": interval["low"] > 0', '"区间不含 0": True', "evaluate"),
    ("cooling/evaluate.py", 'new["worst_area"] >= PASS_AREA', 'new["ready"] >= PASS_AREA', "evaluate"),
    ("cooling/evaluate.py", 'interval["diff"] >= PASS_MINUTES', 'interval["diff"] > 0', "evaluate"),
    ("cooling/evaluate.py", 'if not judge["速度规则换掉每个区一个数"]["pass"]:', 'if False:', "evaluate"),
    ("sql/07_area_day.sql", 'u.kw < m.comp_kw', 'u.kw < m.off_kw', "measures"),
    ("sql/07_area_day.sql", "TIME '13:30' AND TIME '16:29'", "TIME '12:30' AND TIME '16:29'", "measures"),
    ("sql/08_cold_list.sql", 'below_24 >= 0.8 * readings', 'below_24 > 0.8 * readings', "measures"),
    ("sql/08_cold_list.sql", 'paused_minutes <= 0.05 * on_minutes', 'paused_minutes <= 0.10 * on_minutes', "measures"),
    ("sql/08_cold_list.sql", "WHEN cold_share >= 0.8 AND nonstop_share >= 2.0 / 3 THEN '建议调高'", "WHEN cold_share >= 0.8 OR nonstop_share >= 2.0 / 3 THEN '建议调高'", "measures"),
    ("sql/08_cold_list.sql", 'days_with_reading < 20', 'days_with_reading < 1', "measures"),
    ("scripts/measure.py", 'if r["area"] in BAD_SENSOR:', 'if False:', "measures"),
    ("scripts/measure.py", '"pass": len(a & b) >= 0.8 * len(a)', '"pass": True', "measures"),
    ("sql/09_night_units.sql", "(ts - INTERVAL 5 HOUR)::DATE", "ts::DATE", "measures"),
    ("sql/09_night_units.sql", 'FILTER (on_minutes >= 60) >= 3', 'FILTER (on_minutes >= 60) >= 2', "measures"),
    ("sql/10_kwh_by_reading.sql", "AND area <> '5楼1区'", "", "measures"),
    ("sql/13_weekly_kwh.sql", 'HAVING count(*) >= 3', 'HAVING count(*) >= 1', "measures"),
    ("cooling/limits.py", 'min(HIGH, now + STEP)', 'now + STEP', "limits"),
    ("cooling/limits.py", 'if now <= LOW:', 'if now < LOW - 5:', "limits"),
    ("cooling/limits.py", 'STEP = 1 ', 'STEP = 2 ', "limits"),
    ("cooling/limits.py", 'if len(wants) == 2:', 'if len(wants) == 3:', "limits"),
    ("cooling/limits.py", 'if reads_cold:', 'if False:', "limits"),
    ("cooling/comments.py", 'or area != find_area(text):', 'or False:', "comments"),
    ("cooling/comments.py", 'or answer.get("feeling") not in FEELING:', 'or False:', "comments"),
    ("cooling/comments.py", 'answer["feeling"] == "又冷又热" or', '', "comments"),
    ("cooling/comments.py", '{"冷": WARMER, "热": COOLER,', '{"冷": COOLER, "热": WARMER,', "comments"),
    ("scripts/read_comments.py", 'if r["prompt"] == mark', '', "comments"),
    ("cooling/comments.py", 'if hot and cold:', 'if False:', "comments"),
    ("cooling/comments.py", 're.sub(DECOYS, " ", text)', 'text', "comments"),
    ("cooling/comments.py", 'needless = [i for i in wrong if golds[i]["direction"] == NONE]', 'needless = []', "comments"),
    ("cooling/comments.py", 'model["wrong_or_missed"] <= 0.5 * rules["wrong_or_missed"]', 'model["wrong_or_missed"] <= rules["wrong_or_missed"]', "comments"),
    ("cooling/comments.py", 'fewer = model["wrong_or_missed"] < rules["wrong_or_missed"]', 'fewer = True', "comments"),
    ("cooling/comments.py", 'model["needless"] <= 2', 'model["needless"] <= 30', "comments"),
    ("cooling/trial.py", 'critical * math.sqrt(2 * pooled / per_group)', 'math.sqrt(2 * pooled / per_group)', "trial"),
    ("cooling/trial.py", 'second += math.log(1 - drop)', 'second -= 0', "trial"),
    ("cooling/plan.py", 'guess + margin + SPARE))', 'guess + margin))', "plan"),
    ("scripts/final_exam.py", 'if not ignore_result and (RESULTS / "exam.json").exists():', 'if False:', "plan"),
    ("scripts/final_exam.py", 'if git("diff", "--quiet", TAG, "--", "sql", "cooling", "scripts").returncode:', 'if False:', "plan"),
    ("cooling/render.py", '"没过线：没做到“"', '"过线“"', "docs"),
    ("cooling/render.py", 'return f"{100 * x:.{digits}f}%"', 'return f"{100 * x + 1:.{digits}f}%"', "docs"),
]


def run_tests(root, pattern):
    """有测试没过返回 True。说明里写着测试有几项、改坏几处，跑到一半时对不上是正常的，那一条不算。"""
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "--deselect",
                        "tests/test_docs.py::test_documents_are_up_to_date", *pattern], cwd=root, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if r.returncode not in (0, 1):
        raise SystemExit("测试没跑起来：\n" + r.stdout[-2000:] + r.stderr[-2000:])
    return r.returncode == 1


def copy_repo(tmp):
    copy = Path(tmp) / "repo"
    shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "data", "__pycache__", ".pytest_cache", ".venv*"))
    return copy


def try_one(name, old, new, hint):
    """返回哪一组测试发现的，没发现返回 None。"""
    with tempfile.TemporaryDirectory() as tmp:
        copy = copy_repo(tmp)
        path = copy / name
        text = path.read_text(encoding="utf-8")
        if old not in text:
            raise SystemExit(f"{name} 里找不到要改的这一句：{old}")
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
        if run_tests(copy, [f"tests/test_{hint}.py"]):
            return hint
        return "别的测试" if run_tests(copy, []) else None


def count_tests():
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return int(re.search(r"(\d+) tests? collected", r.stdout)[1])


def main():
    if "--check" in sys.argv:
        old = json.loads(OUT.read_text(encoding="utf-8"))
        assert old["total"] == old["caught"] == len(MUTANTS) and old["tests"] == count_tests(), "存档过期了，重跑一遍"
        for m in MUTANTS[::8]:
            assert try_one(*m), f"没被发现：{m[0]}：{m[1]}"
        print("抽查", len(MUTANTS[::8]), "处，都被发现")
        return
    stop_at = time.time() + (float(sys.argv[1]) if len(sys.argv) > 1 else 1e9)
    with tempfile.TemporaryDirectory() as tmp:
        if run_tests(copy_repo(tmp), []):
            sys.exit("没改坏的代码测试就没全过，先修好")
    done = {tuple(r["key"]): r for r in json.loads(OUT.read_text(encoding="utf-8"))["mutants"]} if OUT.exists() else {}
    for m in MUTANTS:
        if m[:3] not in done:
            if time.time() > stop_at:
                break
            by = try_one(*m)
            done[m[:3]] = {"key": list(m[:3]), "caught": by is not None, "by": by}
            print("发现" if by else "漏了！", by, m[0], m[1][:60], flush=True)
        rows = [done[k[:3]] for k in MUTANTS if k[:3] in done]
        OUT.write_text(json.dumps({"tests": 0, "total": len(MUTANTS), "caught": sum(r["caught"] for r in rows), "mutants": rows},
                                  ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    if len(done) < len(MUTANTS):
        sys.exit(75)
    out = json.loads(OUT.read_text(encoding="utf-8"))
    out["tests"] = count_tests()
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(out["caught"], "/", out["total"], "处被发现；测试", out["tests"], "项")


if __name__ == "__main__":
    main()

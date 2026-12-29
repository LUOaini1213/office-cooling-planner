"""说明和网页里的数，要和 results/ 一样；results/ 里的数，要能从存好的小表重算出来。"""
import json
import math
import re
import shutil
import subprocess

import pytest
from conftest import ROOT

import trial as trial_script
from cooling import db, events, render, trial
from cooling.config import (ADJUST, EXAM, LEARN_END, MAX_LEAD, PASS_ALL, PASS_AREA, PASS_MINUTES, READY_SHARE, REHEARSALS,
                            SENSORS_BACK, SPARE)
from cooling.evaluate import compare
from measure import cold_list, compare_lists

RESULTS = ROOT / "results"


def stored(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def test_documents_are_up_to_date():
    for path, text in render.outputs().items():
        assert path.read_text(encoding="utf-8") == text, f"{path.name} 没有重新生成"
        assert path.suffix != ".md" or not re.search(r"\{\{\w+\}\}| \? ", text), f"{path.name} 里还有没填的数"


@pytest.fixture(scope="module")
def starts():
    return events.read([RESULTS / "events.csv"])


@pytest.mark.parametrize("name, kind, days", [("rehearsal", "午休", REHEARSALS["7到8月"]), ("seen", "早上", (LEARN_END, ADJUST, EXAM))])
def test_method_scores_recompute(starts, name, kind, days):
    old = stored("seen_mornings.json")["target25"] if name == "seen" else \
        next(r for r in stored("rehearsal.json")["main"] if r["rehearsal"] == "7到8月" and r["kind"] == kind)
    names = ["全楼一个数", "每个区一个数", "速度规则", "最近最长一次"]
    new = compare(starts, kind, *days, names=names)
    assert new["events"] == old["events"]
    for n in names:
        assert json.loads(json.dumps(new["methods"][n])) == old["methods"][n]
    assert new["judge"]["速度规则换掉每个区一个数"] == old["judge"]["速度规则换掉每个区一个数"]


@pytest.mark.skipif(not (RESULTS / "exam.json").exists(), reason="还没考")
def test_exam_scores_recompute():
    old = stored("exam.json")["target25"]
    names = ["全楼一个数", "每个区一个数", "速度规则", "最近最长一次"]
    new = compare(events.read([RESULTS / "events.csv", RESULTS / "exam_events.csv"]), "午休", LEARN_END, ADJUST, EXAM, names=names)
    assert new["events"] == old["events"] and new["never_cooled"] == old["never_cooled"]
    for n in names:
        assert json.loads(json.dumps(new["methods"][n])) == old["methods"][n]


def test_events_file_has_no_exam_restarts():
    text = (RESULTS / "events.csv").read_text(encoding="utf-8")
    assert not re.search(r"^午休,[^,]+,2019-(09|10|11|12)", text, re.M)
    assert re.search(r"^早上,[^,]+,2019-10", text, re.M)


def test_cold_lists_recompute_from_the_small_tables():
    got = {}
    for name, (first, last) in {"area_day_to_august.csv": (SENSORS_BACK, ADJUST[1]), "area_day_autumn.csv": EXAM}.items():
        con = db.connect()
        con.execute(f"CREATE TABLE area_day AS SELECT * FROM read_csv('{(RESULTS / name).as_posix()}', header = true)")
        got[name] = cold_list(con, first, last)
    before, after = got.values()
    pick = [(r["area"], r["advice"]) for r in before]
    assert pick == [(r["area"], r["advice"]) for r in stored("measures_august.json")["cold_list"]]
    check = stored("cold_check.json")
    again = compare_lists(before, after)
    assert {k: check[k] for k in again} == again


def test_trial_numbers_recompute():
    old, weeks = stored("trial.json"), trial.read_weeks(RESULTS / "weekly_kwh_to_august.csv")
    pairs = trial.windows(weeks, old["candidates"])
    assert len(pairs) == old["windows"]
    assert round(trial.seen_share(pairs, 6, 0.10), 3) == old["seen_at_10"]
    assert trial.seen_share(pairs, 6, old["six_against_six"] / 100) >= 0.8 > trial.seen_share(pairs, 6, old["six_against_six"] / 100 - 0.01)
    assert trial_script.RESULTS == RESULTS


def page_data():
    text = (ROOT / "docs/index.html").read_text(encoding="utf-8")
    return text, json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', text, re.S)[1])


def test_page_works_offline_and_uses_python_tables():
    text, data = page_data()
    assert not re.search(r'<(script|link|img)[^>]+(src|href)="https?:', text)
    tables = json.loads(json.dumps(render.tables()))
    assert data["decide"] == tables["decide"] and len(data["decide"]) == 32
    assert data["setpoint"] == tables["setpoint"] and data["setpoint"]["warmer"]["20"][0] == 21
    assert data["decide"]["11010"]["to_engineer"] and data["decide"]["11000"]["direction"] == "warmer"


def test_page_never_shows_exam_days_or_the_bad_sensor():
    _, data = page_data()
    assert len(data["days"]) == 5
    for d in data["days"]:
        assert d["day"] < "2019-09-01" and len(d["areas"]) == 24
        bad = next(a for a in d["areas"] if a["area"] == "5楼1区")
        assert bad["reading"] is None and bad["plan"] is None and not bad["cold"]
        assert sum(a["cold"] for a in d["areas"]) == 22
        for a in d["areas"]:
            if a["plan"]:
                fixed, reading = a["plan"]["fixed"], a["plan"]["reading"]
                assert 0 <= fixed["lead"] <= MAX_LEAD
                n, ok, most, spare = map(int, re.search(r"的 (\d+) 个早上里，(\d+) 个在 (\d+) 分钟内.*保险 (\d+) 分钟", fixed["why"]).groups())
                assert fixed["lead"] == most + spare and spare == SPARE and READY_SHARE * n <= ok <= n
                assert reading is None or by_hand(reading["why"]) == reading["lead"]


def by_hand(why):
    """只看单子上写的那句话，把提前量重算一遍。"""
    guess = 0
    if "高出" in why:
        over, pace = (float(re.search(p, why)[1]) for p in (r"高出 ([\d.]+) 度", r"降 1 度约 ([\d.]+) 分钟"))
        guess = math.ceil(round(over * pace, 2))
    sign, extra = re.search(r"(加|减)这个区的余量 (\d+) 分钟", why).groups()
    return min(MAX_LEAD, max(0, guess + (int(extra) if sign == "加" else -int(extra)) + SPARE))


@pytest.mark.skipif(not shutil.which("node"), reason="没有 node")
def test_page_script_parses(tmp_path):
    text, _ = page_data()
    script = re.findall(r"<script>(.*?)</script>", text, re.S)[0]
    (tmp_path / "page.js").write_text(script, encoding="utf-8")
    assert subprocess.run(["node", "--check", str(tmp_path / "page.js")]).returncode == 0


def public_texts():
    return {p.name: p.read_text(encoding="utf-8") for p in [ROOT / "README.md", *(ROOT / "docs").glob("*.md"), ROOT / "templates/page.html"]}


def test_no_savings_are_claimed():
    for name, text in public_texts().items():
        assert not re.search(r"(省了?|节省|节约|节电)\D{0,6}\d", text), name
        assert "员工到岗" not in text and "员工上班时间" not in text, name
    assert "不说省了多少电" in public_texts()["README.md"]


def test_design_and_config_agree():
    design = public_texts()["design.md"]
    assert f"全体准时不低于 {PASS_ALL:.0%}" in design and f"每个区准时不低于 {PASS_AREA:.0%}" in design
    assert f"至少短 {PASS_MINUTES} 分钟" in design and f"目标比例定 {READY_SHARE:.0%}" in design and f"再加 {SPARE} 分钟保险" in design


def test_exam_text_switches_when_the_exam_is_done():
    v = render.values()
    seen = stored("seen_mornings.json")
    fake = {**seen, "found": 1500, "dropped": {"能用": 1413}, "already_cool": 0.1}
    done = render.exam_values(fake, v)
    assert "只跑了一次" in done["exam_block"] and "单子上用速度规则" in done["headline_body"] and "还没考" not in done["headline_body"]
    real = render.exam_values(render.load_exam(), v)
    assert "没到事先定的 5 分钟，所以单子上用写死的数" in real["headline_body"] and "没做到“至少短 5 分钟”" in real["exam_block"]
    assert "missed the 5-minute mark" in real["headline_en"]
    assert "还没考" in render.exam_values(None, v)["exam_block"]
    failed = json.loads(json.dumps(fake["target25"]))
    j = failed["judge"]["速度规则换掉每个区一个数"]
    j["pass"], j["checks"]["每个区准时不低于 90%"], failed["chosen"] = False, False, "每个区一个数"
    assert "没做到“每个区准时不低于 90%”" in render.judged(failed) and "用**每个区一个数**" in render.judged(failed, final=True)


def test_number_formats():
    assert (render.pct(0.98765), render.pct(0.5, 0), render.one(12.34), render.one(-0.03)) == ("98.8%", "50%", "12.3", "0.0")

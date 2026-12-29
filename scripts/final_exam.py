"""期末考：2019 年 9 月 1 日到 12 月 27 日，午休后重开，四种办法比一次。

    python scripts/final_exam.py --rehearse     # 用 7 到 8 月的午休重开走一遍同样的路，不碰考题
    python scripts/final_exam.py --exam         # 冻结以后由考官跑一次

--exam 只在这几条都满足时才跑：有标签 frozen-before-exam；sql/、cooling/、scripts/ 和标签一模一样；
results/exam.json 还不存在。跑完存 results/exam.json（成绩）和 results/exam_events.csv（每次重开的记录）。
需要先有 COOLING_DATA 里的数据库（download.py、build_db.py、make_events.py 跑过）。
"""
import json
import subprocess
import sys
from datetime import datetime

from _path import DATA, ROOT
from cooling import events
from cooling.config import ADJUST, EXAM, LEARN_END, REHEARSALS
from cooling.db import connect
from cooling.evaluate import compare

TAG = "frozen-before-exam"
RESULTS = ROOT / "results"
RUBRIC = """及格线（docs/design.md 第 6 节）：全体准时不低于 95%；每个区不低于 90%；比每个区一个数至少短 5 分钟；区间不含 0。"""


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8")


def may_run(ignore_result=False):
    """不能考就返回原因。留言那一场也用它查冻结，它自己的成绩另外查。"""
    if not ignore_result and (RESULTS / "exam.json").exists():
        return "已经考过一次了（results/exam.json 在），不许再考"
    if git("rev-parse", "-q", "--verify", f"refs/tags/{TAG}").returncode:
        return f"还没有打冻结标签 {TAG}"
    if git("diff", "--quiet", TAG, "--", "sql", "cooling", "scripts").returncode:
        return "sql/、cooling/、scripts/ 和冻结时不一样了"
    return None


def extract(first, last, exam):
    con = connect(DATA / "cooling.duckdb", read_only=True)
    con.execute(f"SET temp_directory = '{(DATA / 'tmp').as_posix()}'")
    return events.find(con, "午休", first, last, exam=exam)


def grade(paths, days):
    """25 度是正题，26 度是附带的。"""
    out = {"target25": compare(events.read(paths), "午休", *days),
           "target26": compare(events.read(paths, 26), "午休", *days, target=26)}
    for r in out.values():
        print(f"\n目标 {r['target']} 度：{r['events']} 次重开，{r['days']} 天，{r['areas']} 个区；"
              f"{r['never_cooled']} 次 60 分钟没降到（单独列）")
        for name, m in r["methods"].items():
            print(f"  {name}：平均提前 {m['mean_lead']} 分钟，准时 {m['ready']:.2%}，最差的区 {m['worst_area']:.2%}，"
                  f"拉平到 95% 时提前 {m['levelled']['mean_lead'] if m['levelled'] else '做不到'}")
        for name, j in r["judge"].items():
            i = j["interval"]
            print(f"  {name}？{'过线' if j['pass'] else '没过线'}。短 {i['diff']} 分钟（{i['low']} 到 {i['high']}）",
                  {k: "是" if v else "否" for k, v in j["checks"].items()})
        print("  选：", r["chosen"])
    return out


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode == "--rehearse":
        fresh = extract(*ADJUST, exam=False)
        stored = [e for e in events.read([RESULTS / "events.csv"])
                  if e["kind"] == "午休" and ADJUST[0] <= e["day"] <= ADJUST[1]]
        usable = [e for e in fresh if e["dropped"] is None]
        same = [(e["area"], e["start_ts"], e["minutes_25"]) for e in usable] == \
               [(e["area"], e["start_ts"], e["minutes_25"]) for e in stored]
        print("现场重找的 7 到 8 月重开和存档", "一样" if same else "不一样！", len(usable), "次")
        grade([RESULTS / "events.csv"], REHEARSALS["7到8月"])
        sys.exit(0 if same else 1)
    if mode == "--exam":
        reason = may_run()
        if reason:
            sys.exit(reason)
        print(RUBRIC)
        found = extract(*EXAM, exam=True)
        dropped = {}
        for e in found:
            dropped[e["dropped"] or "能用"] = dropped.get(e["dropped"] or "能用", 0) + 1
        print("找到", len(found), "次重开：", dropped)
        events.write_csv(RESULTS / "exam_events.csv", found)
        out = grade([RESULTS / "events.csv", RESULTS / "exam_events.csv"], (LEARN_END, ADJUST, EXAM))
        out.update(found=len(found), dropped=dropped, ran_at=datetime.now().isoformat(timespec="seconds"),
                   commit=git("rev-parse", "HEAD").stdout.strip(), frozen=git("rev-parse", TAG).stdout.strip())
        (RESULTS / "exam.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str) + "\n",
                                           encoding="utf-8", newline="\n")
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()

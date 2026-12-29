"""冻结前的比较。两次彩排（早上和午休各一遍），还有试算时已经看过的 9 到 12 月早上。

    python scripts/compare.py rehearsal     # 选余量用，结果进 results/rehearsal.json
    python scripts/compare.py seen          # 9 到 12 月的早上，试算时看过，不算考试，结果进 results/seen_mornings.json
"""
import json
import sys

from _path import ROOT
from cooling import events
from cooling.config import ADJUST, EXAM, LEARN_END, REHEARSALS
from cooling.evaluate import compare, later_by_ten

EVENTS = [ROOT / "results/events.csv"]


def save(name, data):
    (ROOT / "results" / name).write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n",
                                         encoding="utf-8", newline="\n")


def show(r):
    print(f"{r['kind']} {r['test_days']} 目标 {r['target']} 度，{r['events']} 次，{r['never_cooled']} 次 60 分钟没降到")
    for name, m in r["methods"].items():
        print(f"  {name}：提前 {m['mean_lead']} 分钟，准时 {m['ready']:.1%}，最差的区 {m['worst_area']}")
    for name, j in r["judge"].items():
        print(f"  {name}：短 {j['interval']['diff']}（{j['interval']['low']} 到 {j['interval']['high']}）",
              "过线" if j["pass"] else "没过线", j["checks"])


def rehearsal():
    at25, at26 = events.read(EVENTS), events.read(EVENTS, 26)
    out = {"main": [], "options": [], "target26": []}
    for name, days in REHEARSALS.items():
        for kind in events.KINDS:
            r = compare(at25, kind, *days)
            out["main"].append({"rehearsal": name, **r})
            show(r)
            for share in (0.95, 0.97, 0.99):
                for spare in (0, 1, 2, 3):
                    o = compare(at25, kind, *days, share=share, spare=spare, names=["每个区一个数", "速度规则"])
                    m = o["methods"]["速度规则"]
                    out["options"].append({"rehearsal": name, "kind": kind, "share": share, "spare": spare,
                                           "rule_lead": m["mean_lead"], "rule_ready": m["ready"],
                                           "rule_worst": m["worst_area"],
                                           "area_lead": o["methods"]["每个区一个数"]["mean_lead"],
                                           "pass": o["judge"]["速度规则换掉每个区一个数"]["pass"]})
            if name == "7到8月":
                out["target26"].append(compare(at26, kind, *days, target=26))
    before = [e for e in at25 if e["day"] < EXAM[0]]
    out["later_by_ten"] = {kind: later_by_ten(before, kind) for kind in events.KINDS}
    print(out["later_by_ten"])
    save("rehearsal.json", out)


def seen():
    out = {"target25": compare(events.read(EVENTS), "早上", LEARN_END, ADJUST, EXAM),
           "target26": compare(events.read(EVENTS, 26), "早上", LEARN_END, ADJUST, EXAM, target=26)}
    show(out["target25"])
    save("seen_mornings.json", out)


if __name__ == "__main__":
    {"rehearsal": rehearsal, "seen": seen}[sys.argv[1]]()

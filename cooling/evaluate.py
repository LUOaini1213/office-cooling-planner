"""打分：准时的比例，平均提前几分钟，整天重抽的区间，以及过不过线。"""
from collections import defaultdict

import numpy as np

from .config import (MAX_LEAD, MIN_AREA_COUNT, PASS_ALL, PASS_AREA, PASS_MINUTES, READY_SHARE, RESAMPLES, SPARE, TARGET)
from .events import cooled
from .methods import EXTRA, MAIN, leads


def split(events, kind, learn_end, adjust, test):
    """按日期切成学、调、考三段。"""
    mine = [e for e in events if e["kind"] == kind]
    learn = [e for e in mine if e["day"] < learn_end]
    return learn, *([e for e in mine if a <= e["day"] <= b] for a, b in (adjust, test))


def score(test, lead):
    """只在 60 分钟内降到了的次数里算准时。降不到的另外数。"""
    ok = [(e, x) for e, x in zip(test, lead) if cooled(e)]
    by_area = defaultdict(list)
    for e, x in ok:
        by_area[e["area"]].append(e["need"] <= x)
    areas = {a: {"n": len(v), "ready": round(sum(v) / len(v), 4)} for a, v in sorted(by_area.items())}
    judged = [v["ready"] for v in areas.values() if v["n"] >= MIN_AREA_COUNT]
    return {"mean_lead": round(sum(x for _, x in ok) / len(ok), 2),
            "ready": round(sum(e["need"] <= x for e, x in ok) / len(ok), 4),
            "ready_counting_never": round(sum(e["need"] <= x for e, x in zip(test, lead)) / len(test), 4),
            "worst_area": min(judged) if judged else None, "areas": areas}


def day_interval(test, lead_a, lead_b, seed=0):
    """平均提前量的差（a 减 b）。一抽就抽一整天，抽 2,000 次，取中间 95%。"""
    total, count = defaultdict(float), defaultdict(int)
    for e, a, b in zip(test, lead_a, lead_b):
        if cooled(e):
            total[e["day"]] += a - b
            count[e["day"]] += 1
    days = sorted(total)
    t, n = np.array([total[d] for d in days]), np.array([count[d] for d in days])
    pick = np.random.default_rng(seed).integers(0, len(days), (RESAMPLES, len(days)))
    diffs = t[pick].sum(1) / n[pick].sum(1)
    return {"diff": round(float(t.sum() / n.sum()), 2), "low": round(float(np.quantile(diffs, 0.025)), 2),
            "high": round(float(np.quantile(diffs, 0.975)), 2), "days": len(days)}


def levelled(test, lead, share=PASS_ALL):
    """拉平了再比：全体统一加减几分钟，刚好 95% 准时，这时平均提前几分钟。用到了答案，不参加判定。"""
    ok = [(e["need"], x) for e, x in zip(test, lead) if cooled(e)]
    for shift in range(-MAX_LEAD, MAX_LEAD + 1):
        moved = [min(MAX_LEAD, max(0, x + shift)) for _, x in ok]
        if sum(n <= m for (n, _), m in zip(ok, moved)) >= share * len(ok):
            return {"shift": shift, "mean_lead": round(sum(moved) / len(moved), 2)}
    return None


def verdict(new, interval):
    """new 能不能换掉更简单的那个。四条都要满足。interval 是“旧的减新的”。"""
    checks = {"全体准时不低于 95%": new["ready"] >= PASS_ALL,
              "每个区准时不低于 90%": new["worst_area"] is not None and new["worst_area"] >= PASS_AREA,
              "至少短 5 分钟": interval["diff"] >= PASS_MINUTES,
              "区间不含 0": interval["low"] > 0}
    return {"checks": checks, "pass": all(checks.values())}


def later_by_ten(events, kind):
    """晚开 10 分钟，会不会热得多、降得慢？用关着的时候读数升多快来估。返回升几度、因此多用几分钟。"""
    rises, paces = [], []
    for e in events:
        if e["kind"] == kind and e["pace"] is not None:
            waited = 15 if kind == "午休" else (e["start_ts"].hour * 60 + e["start_ts"].minute) - 390
            if waited >= 10:
                rises.append((e["temp_start"] - e["temp_known"]) / waited * 10)
                paces.append(e["pace"])
    rise, pace = float(np.median(rises)), float(np.median(paces))
    return {"starts": len(rises), "rise": round(rise, 2), "pace": round(pace, 1), "extra_minutes": round(rise * pace, 1)}


def choose(judge):
    """过了线才换。一级一级来：先看规则能不能换掉固定的数，再看树能不能换掉规则。"""
    if not judge["速度规则换掉每个区一个数"]["pass"]:
        return "每个区一个数"
    return "提升树" if judge.get("提升树换掉速度规则", {}).get("pass") else "速度规则"


def compare(events, kind, learn_end, adjust_days, test_days, target=TARGET, share=READY_SHARE, spare=SPARE,
            names=None):
    """四种办法（和两个陪看的）在同一段考题上的成绩，外加判定。"""
    learn, adjust, test = split(events, kind, learn_end, adjust_days, test_days)
    names = names or MAIN + [n for n in EXTRA if n != "头天傍晚估" or kind == "早上"]
    lead, out = {}, {}
    for name in names:
        lead[name], margins = leads(name, learn, adjust, test, target, share, spare)
        out[name] = {**score(test, lead[name]), "margins": margins, "levelled": levelled(test, lead[name])}
    rule = day_interval(test, lead["每个区一个数"], lead["速度规则"])
    judge = {"速度规则换掉每个区一个数": {"interval": rule, **verdict(out["速度规则"], rule)}}
    if "提升树" in lead:
        trees = day_interval(test, lead["速度规则"], lead["提升树"])
        judge["提升树换掉速度规则"] = {"interval": trees, **verdict(out["提升树"], trees)}
    chosen = choose(judge)
    return {"kind": kind, "target": target, "share": share, "spare": spare, "events": len(test),
            "never_cooled": sum(not cooled(e) for e in test), "areas": len({e["area"] for e in test}),
            "days": len({e["day"] for e in test}), "learn_events": len(learn), "adjust_events": len(adjust),
            "test_days": [str(d) for d in test_days], "methods": out, "judge": judge, "chosen": chosen}

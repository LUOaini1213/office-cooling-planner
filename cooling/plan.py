"""把提前量写成工程师看得懂的一行：提前几分钟，为什么。

单子上用的是“每个区一个数”：考题里速度规则没过事先定的线。按读数算的数只跟在后面当参考。
"""
import math

from .config import MAX_LEAD, SPARE, TARGET
from .events import cooled
from .methods import leads, overall_pace, rule_inputs


def degrees(x):
    return f"{x:.1f} 度"


def explain_fixed(needs, margin):
    """写死的数是怎么来的。needs 是定余量那两个月里，每次用了几分钟。返回 (分钟数, 一句话)。"""
    total = min(MAX_LEAD, max(0, margin + SPARE))
    return total, (f"天天一样：定余量的 {len(needs)} 个早上里，{sum(n <= margin for n in needs)} 个在 {margin} 分钟内"
                   f"凉到 {TARGET} 度，再加保险 {SPARE} 分钟。")


def explain(reading, pace, margin, when):
    """按读数算的数，一项一项加给人看。返回 (分钟数, 一句话)。"""
    guess = math.ceil(round(max(0.0, reading - TARGET) * pace, 2))
    total = min(MAX_LEAD, max(0, guess + margin + SPARE))
    if reading > TARGET:
        text = f"{when} {degrees(reading)}，高出 {degrees(reading - TARGET)}；这个区最近降 1 度约 {pace:.1f} 分钟，估 {guess} 分钟"
    else:
        text = f"{when} {degrees(reading)}，已经不高于 {TARGET} 度，估 0 分钟"
    text += f"，{'加' if margin >= 0 else '减'}这个区的余量 {abs(margin)} 分钟，再加保险 {SPARE} 分钟"
    return total, text + ("，不够 0 的算 0。" if guess + margin + SPARE < 0 else "。")


def morning_plan(events, split, day):
    """某一天早上每个区提前几分钟。fixed 是单子上用的写死的数，头天就能定；reading 是按 6 点半读数算的，只作参考。

    split 是 (学到哪天以前, (调的头一天, 调的最后一天))。返回 {区: {...}}。没有温度计、温度计不可信的区不在里面；
    那天早上没有可用读数的区，只有 fixed，reading 是 None。
    """
    learn_end, (first, last) = split
    mine = [e for e in events if e["kind"] == "早上"]
    learn = [e for e in mine if e["day"] < learn_end]
    adjust = [e for e in mine if first <= e["day"] <= last]
    today = [e for e in mine if e["day"] == day]
    out = {}
    for area, margin in leads("每个区一个数", learn, adjust, [])[1].items():
        if area != "全楼":
            minutes, text = explain_fixed([e["need"] for e in adjust if e["area"] == area and cooled(e)], margin)
            out[area] = {"fixed": {"lead": minutes, "why": text}, "reading": None, "needed": None, "started": None}
    fallback = overall_pace(learn, TARGET)
    rule, margins = leads("速度规则", learn, adjust, today)
    for e, x in zip(today, rule):
        if e["area"] in out:
            minutes, text = explain(*rule_inputs(e, fallback), margins.get(e["area"], margins["全楼"]), "6 点半的读数是")
            assert minutes == x                                  # 写给人看的算式必须和算法一致
            out[e["area"]].update(reading={"lead": x, "why": text}, needed=e["need"] if cooled(e) else None,
                                  started=e["start_ts"].strftime("%H:%M"))
    return out

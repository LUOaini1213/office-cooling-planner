"""把速度规则算出来的提前量，写成工程师看得懂的一行：提前几分钟，为什么。"""
import math

from .config import MAX_LEAD, SPARE, TARGET
from .methods import leads, overall_pace, speed_rule


def degrees(x):
    return f"{x:.1f} 度"


def explain(reading, pace, margin, when):
    """把提前量一项一项加给人看。返回 (分钟数, 一句话)。"""
    guess = math.ceil(max(0.0, reading - TARGET) * pace)
    total = min(MAX_LEAD, max(0, guess + margin + SPARE))
    if reading > TARGET:
        text = f"{when} {degrees(reading)}，高出 {degrees(reading - TARGET)}；这个区最近降 1 度约 {pace:.1f} 分钟，估 {guess} 分钟"
    else:
        text = f"{when} {degrees(reading)}，已经不高于 {TARGET} 度，估 0 分钟"
    text += f"，{'加' if margin >= 0 else '减'}这个区的余量 {abs(margin)} 分钟，再加保险 {SPARE} 分钟"
    return total, text + ("，不够 0 的算 0。" if guess + margin + SPARE < 0 else "。")


def morning_plan(events, split, day):
    """某一天早上每个区提前几分钟：头天傍晚一版，6 点半看过读数再来一版。

    split 是 (学到哪天以前, (调的头一天, 调的最后一天))。返回 {区: {...}}，没有可用读数的区不在里面。
    """
    learn_end, (first, last) = split
    mine = [e for e in events if e["kind"] == "早上"]
    learn = [e for e in mine if e["day"] < learn_end]
    adjust = [e for e in mine if first <= e["day"] <= last]
    today = [e for e in mine if e["day"] == day]
    fallback = overall_pace(learn, TARGET)
    out = {}
    for key, method, known, when in (("evening", "头天傍晚估", "usual_known", "最近 5 次早上 6 点半的中间值是"),
                                     ("morning", "速度规则", "temp_known", "6 点半的读数是")):
        lead, margins = leads(method, learn, adjust, today)
        for e, x in zip(today, lead):
            reading = e[known] if e[known] is not None else e["temp_known"]
            pace = e["pace"] if e["pace"] is not None else fallback
            minutes, text = explain(reading, pace, margins.get(e["area"], margins["全楼"]), when)
            assert minutes == x and math.ceil(speed_rule(e, fallback, TARGET, known)) == math.ceil(
                max(0.0, reading - TARGET) * pace)          # 写给人看的算式必须和算法一致
            out.setdefault(e["area"], {})[key] = {"lead": x, "why": text}
    for e in today:
        out[e["area"]].update(needed=e["need"] if e["need"] <= MAX_LEAD else None,
                              started=e["start_ts"].strftime("%H:%M"))
    return out

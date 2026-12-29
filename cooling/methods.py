"""四种办法。每一种都是“先估一个数，再加余量”，只是估法和余量按什么分不一样。

    全楼一个数     估 0 分钟，全楼共用一个余量
    每个区一个数   估 0 分钟，每个区一个余量
    速度规则       （读数 - 目标）× 这个区最近降 1 度要几分钟，每个区一个余量
    提升树         很多棵小决策树接力估出来的分钟数，每个区一个余量
另有两个只看看、不参加判定的：
    最近最长一次   这个区最近 20 次里最长的那次
    头天傍晚估     速度规则，但 6 点半的读数还不知道，用最近 5 天的中间值代替
最后都再加 2 分钟保险。
"""
import math

import numpy as np

from .config import MAX_LEAD, READY_SHARE, SPARE, TARGET
from .events import cooled

MAIN = ["全楼一个数", "每个区一个数", "速度规则", "提升树"]
EXTRA = ["最近最长一次", "头天傍晚估"]


def overall_pace(learn, target):
    """学的那一段全楼合起来，降 1 度要几分钟。只在一个区最近的记录不够时顶上。"""
    ok = [e for e in learn if cooled(e) and e["temp_known"] > target]
    return sum(e["need"] for e in ok) / sum(e["temp_known"] - target for e in ok)


def speed_rule(e, fallback, target=TARGET, known="temp_known"):
    """还要降几度 × 最近降 1 度要几分钟。读数已经不高于目标，就是 0。

    读数和快慢都先留一位小数再算，单子上写的数就是算的时候用的数，工程师拿笔也能算出一样的结果。
    """
    reading, pace = rule_inputs(e, fallback, known)
    return round(max(0.0, reading - target) * pace, 2)


def rule_inputs(e, fallback, known="temp_known"):
    """这个区的读数，和最近降 1 度要几分钟，各留一位小数。"""
    reading = e[known] if e[known] is not None else e["temp_known"]
    return round(reading, 1), round(e["pace"] if e["pace"] is not None else fallback, 1)


def tree_inputs(events, areas, fallback, target):
    """树拿到的东西：速度规则用的全都有，另加湿度、亮度、星期几、几点开、停了多久、最近几次用了多久。"""
    def num(x):
        return math.nan if x is None else float(x)
    return np.array([[areas.index(e["area"]) if e["area"] in areas else math.nan, e["temp_known"],
                      max(0.0, e["temp_known"] - target), num(e["pace"]), speed_rule(e, fallback, target),
                      num(e["longest"]), num(e["last_need"]), num(e["mean_need"]), num(e["rh_known"]),
                      num(e["lux_known"]), e["start_ts"].weekday(), e["days_since"], e["off_minutes"],
                      e["start_ts"].hour * 60 + e["start_ts"].minute] for e in events], float)


def fit_trees(learn, areas, fallback, target):
    from sklearn.ensemble import HistGradientBoostingRegressor
    model = HistGradientBoostingRegressor(loss="quantile", quantile=0.8, max_iter=200, learning_rate=0.05,
                                          max_leaf_nodes=15, min_samples_leaf=20, categorical_features=[0],
                                          early_stopping=False, random_state=0)
    model.fit(tree_inputs(learn, areas, fallback, target), [min(e["need"], MAX_LEAD) for e in learn])
    return model


def margin(needs, guesses, share=READY_SHARE):
    """最小的整数分钟，使得“估的 + 余量”够用的次数占到 share。可以是负数。"""
    short = sorted(n - g for n, g in zip(needs, guesses))
    return short[max(0, math.ceil(share * len(short) - 1e-9) - 1)]


def leads(name, learn, adjust, test, target=TARGET, share=READY_SHARE, spare=SPARE):
    """学完、调完，给 test 里的每一次开机一个提前量（整数分钟，0 到 60）。返回 (提前量列表, 余量)。"""
    fallback = overall_pace(learn, target)
    if name == "最近最长一次":
        return [min(MAX_LEAD, int(e["longest"]) + spare) if e["longest"] is not None else MAX_LEAD for e in test], {}
    if name in ("全楼一个数", "每个区一个数"):
        def guess(events):
            return [0] * len(events)
    elif name == "速度规则":
        def guess(events):
            return [math.ceil(speed_rule(e, fallback, target)) for e in events]
    elif name == "头天傍晚估":
        def guess(events):
            return [math.ceil(speed_rule(e, fallback, target, "usual_known")) for e in events]
    elif name == "提升树":
        areas = sorted({e["area"] for e in learn})
        model = fit_trees(learn, areas, fallback, target)

        def guess(events):
            return [math.ceil(x) for x in model.predict(tree_inputs(events, areas, fallback, target)).round(6)]
    else:
        raise ValueError(name)
    usable = [e for e in adjust if cooled(e)]          # 60 分钟降不到的，加多少余量都没用
    needs, guesses = [e["need"] for e in usable], guess(usable)
    everyone = margin(needs, guesses, share)
    margins = {}
    if name != "全楼一个数":
        for area in sorted({e["area"] for e in usable}):
            mine = [i for i, e in enumerate(usable) if e["area"] == area]
            if len(mine) >= 5:
                margins[area] = margin([needs[i] for i in mine], [guesses[i] for i in mine], share)
    out = [min(MAX_LEAD, max(0, g + margins.get(e["area"], everyone) + spare)) for e, g in zip(test, guess(test))]
    return out, {"全楼": everyone, **margins}

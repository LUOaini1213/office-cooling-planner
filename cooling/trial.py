"""试点要多大才看得出来。拿过去真实的每周用电，假装有几个区用电少了几成，看十次里有几次看得出来。"""
import csv
import math
from collections import defaultdict
from datetime import date, timedelta

import numpy as np

# 双侧 5% 的 t 检验临界值，按自由度查表
T_CRITICAL = {8: 2.306, 10: 2.228, 12: 2.179, 14: 2.145, 16: 2.120, 18: 2.101, 20: 2.086}
WEEKS = 4


def read_weeks(path):
    """{周一的日期: {区: 平均每个工作日几千瓦时}}"""
    out = defaultdict(dict)
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            out[date.fromisoformat(r["week"])][r["area"]] = float(r["kwh_per_day"])
    return out


def windows(weeks, areas):
    """连着 8 周、每个区每 4 周里至少有 3 周数的，都能当一次假试点。返回每个区前四周、后四周的平均。"""
    found = []
    for start in sorted(weeks):
        span = [start + timedelta(weeks=k) for k in range(2 * WEEKS)]
        halves = []
        for part in (span[:WEEKS], span[WEEKS:]):
            halves.append([[weeks[w][a] for w in part if w in weeks and a in weeks[w]] for a in areas])
        if all(len(v) >= 3 for half in halves for v in half):
            found.append(np.array([[sum(v) / len(v) for v in half] for half in halves]))
    return found


def seen_share(pairs, per_group, drop, swap=False, tries=4000, seed=0):
    """真少用了 drop 的时候，有几成的试点看得出来（两组变化的差，t 检验过 5%）。

    swap=False：一组调高，一组不动，比前四周和后四周。
    swap=True：前四周第一组调高，后四周换成第二组。每个区都既当过试验又当过对照。
    """
    rng = np.random.default_rng(seed)
    critical, hits = T_CRITICAL[2 * per_group - 2], 0
    for _ in range(tries):
        before, after = pairs[rng.integers(len(pairs))]
        pick = rng.permutation(len(before))[:2 * per_group]
        a, b = pick[:per_group], pick[per_group:]
        change = np.log(after) - np.log(before)
        first, second = change[a].copy(), change[b].copy()
        if swap:
            first -= math.log(1 - drop)              # 第一组前四周少用了
            second += math.log(1 - drop)             # 第二组后四周少用了
        else:
            first += math.log(1 - drop)
        pooled = (first.var(ddof=1) + second.var(ddof=1)) / 2
        hits += abs(first.mean() - second.mean()) > critical * math.sqrt(2 * pooled / per_group)
    return hits / tries


def smallest_visible(pairs, per_group, swap=False, power=0.8, **kw):
    """十次里有八次看得出来，最少要少用百分之几。从 1% 往上一格一格试，到 60% 还不行返回 None。"""
    for percent in range(1, 61):
        if seen_share(pairs, per_group, percent / 100, swap, **kw) >= power:
            return percent
    return None


def groups(sizes, seed=20190902):
    """按平时用电多少排队，相邻两个配成一对。抽一半的对调高用电多的那个，另一半调高用电少的，两组才差不多大。

    sizes：{区: 千瓦时}。取前 6 对。
    """
    order = sorted(sizes, key=lambda a: (-sizes[a], a))
    pairs = [order[i:i + 2] for i in range(0, 12, 2)]
    bigger = set(np.random.default_rng(seed).permutation(len(pairs))[:len(pairs) // 2].tolist())
    raise_ = [p[0] if i in bigger else p[1] for i, p in enumerate(pairs)]
    return {"raise": sorted(raise_), "leave": sorted(set(order[:12]) - set(raise_)), "pairs": pairs}

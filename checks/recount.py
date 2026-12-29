"""考完以后的复算：不用项目里的任何代码，从原始文件重新找一遍开机、重算一遍考试成绩，和 results/ 比。

    python checks/recount.py [最多跑几秒]      # 要另装 pandas。原始文件在 COOLING_DATA/raw。返回 75 是没跑完，再跑一次接着来

由没参与开发的 AI 助手按 docs/metrics.md 的口径写。做法和项目不同：项目用 SQL 连成段，这里用 pandas 一层楼一层楼地扫。
对完把次数写进 results/recount.json；有一处对不上就停下来报出来。
"""
import json
import math
import os
import pickle
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("COOLING_DATA") or ROOT / "data")
MINUTE = np.timedelta64(1, "m")


def one_floor(floor):
    """一层楼的全部开机：早上的和午休的，每次降到 25 度、26 度用了几分钟。"""
    parts = []
    for year in (2018, 2019):
        d = pd.read_csv(DATA / f"raw/{year}Floor{floor}.csv", low_memory=False, dtype={"Date": str},
                        usecols=lambda c: c == "Date" or "_AC" in c or "degC" in c)
        when = pd.to_datetime(d["Date"], format="%Y-%m-%d %H:%M:%S", errors="coerce")          # 写坏的行读不出时间，丢掉
        d = d[when.notna()].drop(columns="Date")
        d.index = when[when.notna()]
        parts.append(d.apply(pd.to_numeric, errors="coerce"))
    d = pd.concat(parts)
    learn, found = d.index < "2019-07-01", []
    for zone in sorted({re.match(r"z(\d+)_AC", c)[1] for c in d.columns if "_AC" in c}):
        area = f"{floor}楼{zone}区"
        units = d[[c for c in d.columns if c.startswith(f"z{zone}_AC")]]
        kw = units[units[learn].sum().idxmax()]
        high = np.sort(kw[learn & (kw >= 0.5)].to_numpy())
        compressor = round(high[math.ceil(0.99 * len(high)) - 1] / 4, 2)
        temp = d.get(f"z{zone}_S1(degC)", pd.Series(np.nan, d.index)).dropna()
        kw = kw.dropna()
        on, ts = (kw >= (1.5 if area == "2楼2区" else 0.5)).to_numpy(), kw.index.to_numpy()
        first = np.flatnonzero(np.r_[True, (on[1:] != on[:-1]) | (np.diff(ts) != MINUTE)])
        last = np.r_[first[1:], len(on)] - 1
        for k in range(1, len(first)):
            i, before = first[k], first[k - 1]
            if not on[i] or on[before] or ts[i] - ts[last[k - 1]] != MINUTE or last[k] - i < 9:
                continue
            start, off = pd.Timestamp(ts[i]), int(last[k - 1] - before + 1)
            clock = start.hour * 60 + start.minute
            if start.dayofweek > 4 or start >= pd.Timestamp("2019-12-28"):
                continue
            if 300 <= clock <= 600 and off >= 180:
                kind, known_at = "早上", start.normalize() + pd.Timedelta(minutes=390)
            elif 750 <= clock <= 810 and 20 <= off <= 150:
                kind, known_at = "午休", start - pd.Timedelta(minutes=15)
            else:
                continue
            if known_at >= start:
                continue
            busy = np.flatnonzero(kw[start:start + pd.Timedelta(minutes=180)].to_numpy() >= compressor)
            after = temp[start:start + pd.Timedelta(minutes=60)]

            def middle(t):
                r = temp[t - pd.Timedelta(minutes=4):t]
                return None if r.empty else round(float(r.median()), 2)

            def minutes(target):
                hit = after.index[after.to_numpy() <= target]
                return int((hit[0] - start).total_seconds() // 60) if len(hit) else 999
            found.append({"kind": kind, "area": area, "start_ts": start, "off": off, "known": middle(known_at), "at_start": middle(start),
                          "need25": minutes(25), "need26": minutes(26), "readings": len(after), "comp": int(busy[0]) if len(busy) else None})
    return found


def exam_scores(starts):
    """写死的数和速度规则，在考题上平均提前几分钟、准时几成。规则照 docs/metrics.md 重写。"""
    e = starts[(starts.kind == "午休") & (starts.area != "5楼1区") & (starts.comp <= 15) & starts.known.notna()
               & starts.at_start.notna() & (starts.readings >= 50)].sort_values(["area", "start_ts"]).copy()
    e["used"], e["over"], pace = e.need25.clip(upper=60), e.known - 25, []
    for _, g in e.groupby("area"):
        for i in range(len(g)):
            past = g.iloc[max(0, i - 20):i]
            past = past[(past.need25 <= 60) & (past.over > 0)]
            pace.append(round(past.used.sum() / past.over.sum(), 3) if len(past) >= 5 else np.nan)
    e["pace"] = pace
    learn = e[(e.start_ts < "2019-07-01") & (e.need25 <= 60) & (e.over > 0)]
    e["pace"] = e.pace.fillna(learn.need25.sum() / learn.over.sum())
    e["guess"] = [math.ceil(round(max(0, round(k, 1) - 25) * round(p, 1), 2)) for k, p in zip(e.known, e.pace)]
    adjust = e[(e.start_ts >= "2019-07-01") & (e.start_ts < "2019-09-01") & (e.need25 <= 60)]
    test, out = e[(e.start_ts >= "2019-09-01") & (e.need25 <= 60)], {"events": int((e.start_ts >= "2019-09-01").sum())}
    for name, guess in (("每个区一个数", 0), ("速度规则", None)):
        base = (lambda x: x.guess) if guess is None else (lambda x: x.guess * 0)
        margin = {a: sorted(g.need25 - base(g))[math.ceil(0.97 * len(g) - 1e-9) - 1] for a, g in adjust.groupby("area")}
        lead = (base(test) + test.area.map(margin) + 2).clip(0, 60)
        out[name] = {"mean_lead": round(float(lead.mean()), 2), "ready": round(float((test.need25 <= lead).mean()), 4)}
    return out


def main():
    stop, keep = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 1e9), DATA / "recount"
    keep.mkdir(exist_ok=True)
    for floor in range(1, 8):
        path = keep / f"floor{floor}.pkl"
        if not path.exists():
            if time.time() > stop:
                sys.exit(75)
            path.write_bytes(pickle.dumps(one_floor(floor)))
            print(floor, "楼数完", flush=True)
    mine = pd.DataFrame([e for f in range(1, 8) for e in pickle.loads((keep / f"floor{f}.pkl").read_bytes())])
    theirs = pd.concat([pd.read_csv(ROOT / f"results/{n}.csv", parse_dates=["start_ts"]) for n in ("events", "exam_events")])
    both = mine.merge(theirs, on=["kind", "area", "start_ts"])
    differ = {n: int((both[a] != both[b]).sum()) for n, a, b in (("降到 25 度的分钟", "need25", "minutes_25"), ("降到 26 度的分钟", "need26", "minutes_26"),
                                                               ("停了多久", "off", "off_minutes"), ("读数个数", "readings_x", "readings_y"))}
    exam, scores = json.loads((ROOT / "results/exam.json").read_text(encoding="utf-8"))["target25"], exam_scores(mine)
    out = {"starts": len(mine), "project_starts": len(theirs), "matched": len(both), "different": differ, "exam": scores}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    assert len(mine) == len(theirs) == len(both) and not any(differ.values()), "开机记录对不上"
    assert scores["events"] == exam["events"]
    for name in ("每个区一个数", "速度规则"):
        assert scores[name] == {k: exam["methods"][name][k] for k in ("mean_lead", "ready")}, f"{name}的成绩对不上"
    (ROOT / "results/recount.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("全部对上")


if __name__ == "__main__":
    main()

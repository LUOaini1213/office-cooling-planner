from datetime import date

import pytest
from conftest import event

from cooling.evaluate import choose, compare, day_interval, later_by_ten, levelled, score, split, verdict


def test_split_by_date():
    ev = [event(day=d) for d in ("2019-04-30", "2019-05-01", "2019-06-30", "2019-07-01", "2019-08-31", "2019-09-02")]
    learn, adjust, test = split(ev, "早上", date(2019, 5, 1), (date(2019, 5, 1), date(2019, 6, 30)),
                                (date(2019, 7, 1), date(2019, 8, 31)))
    assert [len(x) for x in (learn, adjust, test)] == [1, 2, 2]
    assert split(ev, "午休", date(2019, 5, 1), (date(2019, 5, 1),) * 2, (date(2019, 7, 1),) * 2) == ([], [], [])


def test_ready_means_lead_is_enough_and_never_is_counted_apart():
    test = [event(need=10), event(need=10), event(need=10), event(need=10), event(need=999)]
    s = score(test, [10, 11, 9, 30, 60])
    assert s["ready"] == 0.75 and s["ready_counting_never"] == 0.6
    assert s["mean_lead"] == 15.0                                 # 没降到的那次不进平均
    assert s["worst_area"] is None                                # 不到 20 次，不判
    assert score([event(need=10)] * 20, [10] * 19 + [9])["worst_area"] == 0.95


def test_interval_resamples_whole_days():
    # 每天的差都是 3：怎么抽都是 3
    test = [event(day=f"2019-09-{d:02d}") for d in range(2, 12) for _ in range(5)]
    i = day_interval(test, [13] * 50, [10] * 50)
    assert (i["diff"], i["low"], i["high"], i["days"]) == (3.0, 3.0, 3.0, 10)
    # 同一天的 5 个区完全一样时，10 天只有 10 份信息：区间要比把 50 次当成 50 份信息宽得多
    lead = [10 + (d % 2) * 10 for d in range(10) for _ in range(5)]
    i = day_interval(test, lead, [10] * 50)
    assert i["diff"] == 5.0 and i["high"] - i["low"] > 5


def test_interval_leaves_out_never_cooled():
    test = [event(day="2019-09-02"), event(day="2019-09-03", need=999)]
    assert day_interval(test, [20, 60], [10, 0])["diff"] == 10.0


def test_levelled_moves_everyone_by_the_same_minutes():
    test = [event(need=n) for n in range(1, 21)]
    assert levelled(test, [30] * 20) == {"shift": -11, "mean_lead": 19.0}      # 19 次够了就是 95%


def method(ready=0.97, worst=0.92):
    return {"ready": ready, "worst_area": worst}


def test_all_four_pass_marks_matter():
    good = {"diff": 6.0, "low": 4.0}
    assert verdict(method(), good)["pass"]
    assert verdict(method(0.95, 0.90), {"diff": 5.0, "low": 0.1})["pass"]      # 正好在线上算过
    for m, i in ((method(ready=0.949), good), (method(worst=0.899), good), (method(worst=None), good),
                 (method(), {"diff": 4.9, "low": 4.0}), (method(), {"diff": 6.0, "low": 0.0})):
        assert not verdict(m, i)["pass"]


def test_choose_goes_one_step_at_a_time():
    def judge(rule, trees):
        return {"速度规则换掉每个区一个数": {"pass": rule}, "提升树换掉速度规则": {"pass": trees}}
    assert choose(judge(True, True)) == "提升树"
    assert choose(judge(True, False)) == "速度规则"
    assert choose(judge(False, True)) == "每个区一个数"            # 规则都没过线，不许跳级用树


def test_compare_end_to_end_picks_the_rule_when_readings_matter():
    """造一份数据：要几分钟完全由读数决定。固定的数只能照最热的一天定，规则应该赢。"""
    ev = []
    for month in (4, 5, 6, 7, 8):
        for d in range(1, 29):
            for area in ("3楼1区", "4楼5区"):
                t = 25 + (d * 7 % 5)
                ev.append(event(area=area, day=f"2019-{month:02d}-{d:02d}", temp_known=float(t), need=(t - 25) * 10))
    r = compare(ev, "早上", date(2019, 5, 1), (date(2019, 5, 1), date(2019, 6, 30)),
                (date(2019, 7, 1), date(2019, 8, 31)), names=["每个区一个数", "速度规则", "提升树"])
    assert r["methods"]["每个区一个数"]["mean_lead"] == 42 and r["methods"]["速度规则"]["ready"] == 1.0
    assert r["methods"]["提升树"]["mean_lead"] < 35               # 树也学得会：比写死的 42 短
    assert r["judge"]["速度规则换掉每个区一个数"]["interval"]["diff"] == pytest.approx(20, abs=1)
    assert r["chosen"] == "速度规则"


def test_starting_ten_minutes_later():
    # 6:30 到 7:47 升 0.77 度，就是每 10 分钟 0.1 度；降 1 度要 10 分钟，多用 1 分钟
    ev = [event(temp_known=26.0, temp_start=26.77, pace=10.0)] * 3
    assert later_by_ten(ev, "早上") == {"starts": 3, "rise": 0.1, "pace": 10.0, "extra_minutes": 1.0}

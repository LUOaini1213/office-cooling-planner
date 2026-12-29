import pytest
from conftest import event

from cooling import methods
from cooling.methods import leads, margin, speed_rule


def days(needs, month=7, **kw):
    return [event(day=f"2019-{month:02d}-{i + 1:02d}", need=n, **kw) for i, n in enumerate(needs)]


def test_speed_rule_by_hand():
    # 高出 1.3 度，最近降 1 度要 7.1 分钟：9.23 分钟
    assert speed_rule(event(temp_known=26.3, pace=7.1), 99) == pytest.approx(9.23)
    assert speed_rule(event(temp_known=26.34, pace=7.149), 99) == 9.23       # 先留一位小数再算，和单子上写的一样
    assert speed_rule(event(temp_known=26.1, pace=10.0), 99) == 11.0         # 不能因为小数尾巴多算 1 分钟
    assert speed_rule(event(temp_known=24.0), 99) == 0            # 已经够凉
    assert speed_rule(event(temp_known=26.0, pace=None), 8.0) == 8.0      # 自己的记录不够，用全楼的


def test_margin_is_smallest_that_covers_the_share():
    needs, guesses = [10, 12, 15, 30], [10, 10, 10, 10]           # 差 0、2、5、20
    assert margin(needs, guesses, 1.0) == 20
    assert margin(needs, guesses, 0.75) == 5
    assert margin(needs, guesses, 0.5) == 2
    assert margin([5, 6], [9, 9], 1.0) == -3                      # 平时比估的快，余量可以是负的
    # 40 次里 99% 要全部 40 次，95% 只要 38 次
    assert margin(list(range(40)), [0] * 40, 0.99) == 39 and margin(list(range(40)), [0] * 40, 0.95) == 37


def test_fixed_leads_whole_building_and_per_area():
    adjust = days([10] * 9 + [20]) + days([3] * 10, area="4楼5区")
    test = [event(day="2019-08-01"), event(day="2019-08-01", area="4楼5区"), event(day="2019-08-01", area="7楼7区")]
    learn = days([20] * 5, month=5)
    assert leads("全楼一个数", learn, adjust, test, share=1.0, spare=2)[0] == [22, 22, 22]
    # 没调过的区用全楼的余量
    assert leads("每个区一个数", learn, adjust, test, share=1.0, spare=2)[0] == [22, 5, 22]


def test_speed_rule_lead_adds_margin_and_spare_and_stays_in_range():
    learn = days([20] * 5, month=5)                               # 27 度，20 分钟：每度 10 分钟
    adjust = days([23] * 10, temp_known=27.0, pace=10.0)          # 估 20，实际 23，余量 3
    test = [event(day="2019-08-01", temp_known=26.0), event(day="2019-08-02", temp_known=24.0),
            event(day="2019-08-05", temp_known=33.0)]
    got, margins = leads("速度规则", learn, adjust, test, spare=2)
    assert got == [15, 5, 60] and margins["3楼1区"] == 3


def test_never_cooled_days_do_not_stretch_the_margin():
    adjust = days([10] * 10 + [999])
    assert leads("每个区一个数", days([20], month=5), adjust, adjust[:1], share=0.99, spare=0)[0] == [10]


def test_answers_of_the_test_period_are_never_used():
    learn = [event(area=a, day=f"2019-05-{d:02d}", need=10 + d % 7, temp_known=26 + d % 3)
             for a in ("3楼1区", "4楼5区") for d in range(1, 29)]
    adjust = [event(area=a, day=f"2019-07-{d:02d}", need=12 + d % 5) for a in ("3楼1区", "4楼5区") for d in range(1, 21)]
    test = [event(day=f"2019-08-{d:02d}", need=15, temp_known=25.5 + d / 10) for d in range(1, 10)]
    changed = [{**e, "need": 59} for e in test]
    for name in methods.MAIN + methods.EXTRA:
        assert leads(name, learn, adjust, test)[0] == leads(name, learn, adjust, changed)[0], name


def test_evening_version_does_not_see_the_morning_reading():
    learn, adjust = days([20] * 5, month=5), days([20] * 10)
    a = leads("头天傍晚估", learn, adjust, [event(day="2019-08-01", temp_known=29.0, usual_known=26.0)])[0]
    b = leads("头天傍晚估", learn, adjust, [event(day="2019-08-01", temp_known=24.0, usual_known=26.0)])[0]
    assert a == b == [12]


def test_longest_recent_start():
    learn, adjust = days([20] * 5, month=5), days([20] * 10)
    test = [event(day="2019-08-01", longest=17), event(day="2019-08-02", longest=None), event(day="2019-08-05", longest=60)]
    assert leads("最近最长一次", learn, adjust, test, spare=2)[0] == [19, 60, 60]


def test_unknown_method():
    with pytest.raises(ValueError):
        leads("猜", [event()], [event()], [event()])

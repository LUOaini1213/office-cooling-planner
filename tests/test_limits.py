import pytest

from cooling.limits import COOLER, NONE, WARMER, decide, next_setpoint


@pytest.mark.parametrize("now, direction, new", [
    (24, WARMER, 25), (26.5, WARMER, 27), (27, WARMER, 27), (28, WARMER, 28),
    (20, WARMER, 21), (23.5, WARMER, 24.5),
    (26, COOLER, 25), (24.5, COOLER, 24), (24, COOLER, 24), (22, COOLER, 22), (29, COOLER, 28),
    (22, NONE, 22), (None, WARMER, None)])
def test_next_setpoint(now, direction, new):
    assert next_setpoint(now, direction)[0] == new


def test_never_more_than_one_degree_and_never_further_out():
    for tenth in range(160, 321):
        now = tenth / 10
        for direction in (WARMER, COOLER):
            new = next_setpoint(now, direction)[0]
            assert abs(new - now) <= 1
            outside = max(0, 24 - now, now - 27)
            assert max(0, 24 - new, new - 27) <= outside          # 只往范围里走，不往外走


def test_unknown_direction():
    with pytest.raises(ValueError):
        next_setpoint(24, "hot")


def said(*directions, engineer=False):
    return [{"direction": d, "needs_engineer": engineer} for d in directions]


@pytest.mark.parametrize("advice, reads_cold, comments, direction, engineer", [
    ("建议调高", True, [], WARMER, False),
    ("先去看一眼", True, [], NONE, False),
    ("建议调高", True, said(WARMER), WARMER, False),
    ("先去看一眼", True, said(WARMER), WARMER, False),
    ("不动", False, said(COOLER, COOLER), COOLER, False),
    ("先去看一眼", True, said(COOLER), NONE, True),               # 读数偏低，可是有人说热
    ("建议调高", True, said(COOLER), NONE, True),
    ("不动", False, said(WARMER, COOLER), NONE, True),            # 有人冷有人热
    ("先去看一眼", True, said(NONE), NONE, False),                # 和温度无关
    ("建议调高", True, said(NONE), WARMER, False),
    ("建议调高", True, said(WARMER, engineer=True), NONE, True)])
def test_decide(advice, reads_cold, comments, direction, engineer):
    got = decide(advice, reads_cold, comments)
    assert (got["direction"], got["to_engineer"]) == (direction, engineer)

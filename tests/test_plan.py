from datetime import date

import pytest
from conftest import event

import final_exam
from cooling.plan import explain, explain_fixed, morning_plan


def test_explain_adds_up():
    minutes, text = explain(26.3, 7.1, 5, "6 点半的读数是")
    assert minutes == 10 + 5 + 2
    assert "高出 1.3 度" in text and "估 10 分钟" in text and "余量 5 分钟" in text and "保险 2 分钟" in text
    assert explain(24.0, 7.1, -3, "")[0] == 0 and "减这个区的余量 3 分钟" in explain(24.0, 7.1, -3, "")[1]
    assert explain(33.0, 10.0, 5, "")[0] == 60


def test_fixed_lead_is_explained_by_counting():
    minutes, text = explain_fixed([10, 12, 29, 40], 29)
    assert minutes == 31 and "4 个早上里，3 个在 29 分钟内" in text and "保险 2 分钟" in text
    assert explain_fixed([60], 60)[0] == 60


def test_morning_plan_has_the_fixed_lead_a_reference_and_the_outcome():
    ev = [event(day=f"2019-04-{d:02d}") for d in range(1, 11)] + [event(day=f"2019-05-{d:02d}", need=22) for d in range(1, 21)]
    ev += [event(area="4楼5区", day=f"2019-05-{d:02d}", need=8) for d in range(1, 21)]
    ev += [event(area="7楼1区", day=f"2019-05-{d:02d}", need=30) for d in range(1, 21)]
    ev += [event(day="2019-08-30", temp_known=25.5, usual_known=27.0, need=6),
           event(day="2019-08-30", area="4楼5区", need=999)]
    got = morning_plan(ev, (date(2019, 5, 1), (date(2019, 5, 1), date(2019, 6, 30))), date(2019, 8, 30))
    a = got["3楼1区"]
    assert a["fixed"]["lead"] == 22 + 2 and a["reading"]["lead"] == 5 + 2 + 2
    assert a["needed"] == 6 and a["started"] == "07:47" and got["4楼5区"]["needed"] is None
    # 那天早上没有读数的区，写死的数照样有
    assert got["7楼1区"] == {"fixed": {"lead": 32, "why": explain_fixed([30] * 20, 30)[1]}, "reading": None, "needed": None, "started": None}


class Done:
    def __init__(self, code):
        self.returncode, self.stdout = code, ""


def test_exam_runs_only_when_frozen_and_only_once(tmp_path, monkeypatch):
    monkeypatch.setattr(final_exam, "RESULTS", tmp_path)
    state = {"rev-parse": 0, "diff": 0}
    monkeypatch.setattr(final_exam, "git", lambda *a: Done(state[a[0]]))
    assert final_exam.may_run() is None
    state["diff"] = 1
    assert "不一样" in final_exam.may_run()
    state["rev-parse"] = 1
    assert "标签" in final_exam.may_run()
    state.update({"rev-parse": 0, "diff": 0})
    (tmp_path / "exam.json").write_text("{}")
    assert "已经考过" in final_exam.may_run()
    with pytest.raises(SystemExit):
        monkeypatch.setattr("sys.argv", ["final_exam.py", "--exam"])
        final_exam.main()

"""留言：规则、模型输出的检查、打分。不需要大模型。"""
import json

import pytest
from conftest import ROOT

import read_comments
from cooling import comments
from cooling.comments import check, comment_verdict, find_area, grade, keyword_read, model_read, tidy


@pytest.mark.parametrize("text, area", [
    ("3楼2区好冷", "3楼2区"), ("七楼一区", "7楼1区"), ("5F 5区偏热", "5楼5区"), ("二层的四区", "2楼4区"), ("6楼好冷", None),
    ("2区好冷", None), ("开了3天，5楼4区还是热", "5楼4区"), ("9楼2区", None), ("3楼8区", None)])
def test_find_area(text, area):
    assert find_area(text) == area


@pytest.mark.parametrize("text, direction, engineer", [
    ("太冷了", "warmer", False), ("太热了", "cooler", False), ("冻得发抖", "warmer", False), ("一直冒汗", "cooler", False),
    ("不够凉", "cooler", False), ("一点也不冷", "none", False), ("不热", "none", False), ("温度调高一点", "warmer", False),
    ("温度太低", "warmer", False), ("空调开低一点", "cooler", False), ("不冷不热正好", "none", False),
    ("我冷他热", "none", True), ("空调漏水了", "none", True), ("今天的热搜", "none", False), ("饮水机没热水了", "none", False),
    ("打印机卡纸", "none", False),
    ("想去楼下晒晒太阳", "warmer", False), ("太阳晒进来后背全湿", "cooler", False), ("想把外套脱掉", "cooler", False), ("温度别再往下调了", "warmer", False),
    ("想脱外套", "cooler", False), ("音响声音开大一点", "none", False), ("冷饮机坏了", "none", False), ("食堂的菜都凉了", "none", False), ("今天冷死了", "warmer", False),
    ("最近天气真热，大家多喝水", "none", False), ("外面热死了，屋里倒是冻得慌", "warmer", False), ("忽冷忽热", "none", True), ("空调嗡嗡响，还特别冷", "warmer", True)])
def test_keyword_rules(text, direction, engineer):
    got = keyword_read(text)
    assert (got["direction"], got["needs_engineer"]) == (direction, engineer)
    assert (got["strength"] is None) == (direction == "none")


def answer(**change):
    return {"area": "3楼2区", "feeling": "冷", "strong": True, "broken": False, **change}


def test_check_turns_a_feeling_into_a_direction():
    assert check(answer(), "3楼2区太冷") == {"area": "3楼2区", "direction": "warmer", "strength": "strong", "needs_engineer": False}
    assert check(answer(feeling="热", strong=False), "3楼2区热")["direction"] == "cooler"
    assert check(answer(feeling="热", strong=False), "3楼2区热")["strength"] == "mild"
    for quiet in ("正好", "没提冷热"):
        assert check(answer(feeling=quiet), "3楼2区") == {"area": "3楼2区", "direction": "none", "strength": None, "needs_engineer": False}


def test_check_drops_an_area_that_is_not_in_the_message():
    assert check(answer(), "这边太冷")["area"] is None
    assert check(answer(), "4楼2区太冷")["area"] is None
    assert check(answer(area="没说"), "这边太冷")["area"] is None


@pytest.mark.parametrize("bad", [answer(feeling="调到26度"), answer(feeling=None), {"area": "3楼2区"}, None, [1]])
def test_answers_off_the_list_change_nothing_and_go_to_the_engineer(bad):
    assert check(bad, "3楼2区太冷") == comments.SAFE


def test_conflicts_and_broken_units_go_to_the_engineer():
    got = check(answer(feeling="又冷又热"), "3楼2区又冷又热")
    assert got["needs_engineer"] and got["direction"] == "none" and got["strength"] is None
    assert check(answer(feeling="没提冷热", broken=True), "3楼2区空调滴水")["needs_engineer"]


def test_unreadable_answer_is_safe():
    assert model_read("太冷", raw="{\"area\": ") == comments.SAFE


def test_the_model_cannot_write_a_number():
    kinds = {k: v.get("type") for k, v in comments.SCHEMA["properties"].items()}
    assert "number" not in kinds.values() and "integer" not in kinds.values()
    assert all("enum" in v or v["type"] == "boolean" for v in comments.SCHEMA["properties"].values())


@pytest.mark.parametrize("written, area", [("5-2", "5楼2区"), ("F5Z2", "5楼2区"), ("floor 5 area 2", "5楼2区"), ("五楼二区", "5楼2区"),
                                           (None, None), ("", None), ("null", None), ("5楼", None)])
def test_answer_keys_in_other_spellings(written, area):
    assert tidy({"area": written, "direction": "warmer", "strength": "2"})["area"] == area


def test_unknown_direction_in_the_answers_stops():
    with pytest.raises(ValueError):
        tidy({"direction": "up"})


def r(direction, area=None, strength="mild", engineer=False):
    return {"area": area, "direction": direction, "strength": strength if direction != "none" else None, "needs_engineer": engineer}


def test_grade_counts_each_kind_of_mistake():
    golds = [r("warmer"), r("warmer"), r("cooler"), r("none"), r("none")]
    reads = [r("warmer", strength="strong"), r("cooler"), r("none"), r("warmer"), r("none")]
    g = grade(golds, reads)
    assert (g["asked"], g["not_asked"], g["wrong_or_missed"], g["needless"], g["opposite"]) == (3, 2, 2, 1, 1)
    assert g["wrong_ids"] == [1, 2, 3] and (g["strength_right"], g["strength_of"]) == (0, 1)


@pytest.mark.parametrize("rules, model, needless, ok", [(10, 5, 2, True), (10, 6, 0, False), (10, 5, 3, False), (0, 0, 0, False), (3, 2, 0, False)])
def test_pass_mark(rules, model, needless, ok):
    got = comment_verdict({"wrong_or_missed": rules}, {"wrong_or_missed": model, "needless": needless})
    assert got["pass"] == ok and got["chosen"] == ("模型" if ok else "关键词规则")


def test_answers_can_sit_in_several_places():
    want = {"id": "1", "text": "冷", "kind": None, "area": None, "direction": "warmer", "strength": "mild", "needs_engineer": False}
    gold = {"area": None, "direction": "warmer", "strength": "mild", "needs_engineer": False}
    row = {"id": 1, "text": "冷"}
    assert read_comments.with_answers([{**row, **gold}]) == read_comments.with_answers([{**row, "gold": gold}]) \
        == read_comments.with_answers([row], [{"id": "1", "expected": gold}]) == [want]
    with pytest.raises(SystemExit):
        read_comments.with_answers([row])


def test_raw_answers_are_saved_one_by_one_and_reused(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(read_comments, "ask", lambda text: asked.append(text) or json.dumps(answer(area="没说")))
    rows = [{"id": "1", "text": "冷"}, {"id": "2", "text": "好冷"}]
    path = tmp_path / "raw.jsonl"
    assert read_comments.run(rows[:1], path, float("inf"))
    assert set(read_comments.run(rows, path, float("inf"))) == {"1", "2"} and asked == ["冷", "好冷"]
    assert read_comments.run([{"id": "3", "text": "热"}], path, 0) is None
    monkeypatch.setattr(read_comments, "prompt_mark", lambda: "改过的提示词")
    read_comments.run(rows, path, float("inf"))
    assert asked == ["冷", "好冷"] * 2                              # 提示词变了，全部重问


def test_stored_scores_recompute():
    for name in ("comments_dev", "comments_dev2", "comments_exam"):
        old = json.loads((ROOT / f"results/{name}.json").read_text(encoding="utf-8"))
        if name != "comments_exam":                                # 考题的原文没有放进来
            assert [keyword_read(x["text"]) for x in old["rows"]] == [x["rules"] for x in old["rows"]]
        assert grade(old["rows"], [x["rules"] for x in old["rows"]]) == old["scores"]["关键词规则"]
        assert grade(old["rows"], [x["model_said"] for x in old["rows"]]) == old["scores"]["模型"]
        assert comment_verdict(old["scores"]["关键词规则"], old["scores"]["模型"]) == old["verdict"]


def test_exam_scores_agree_with_the_sealed_grader_and_hold_no_message():
    """封存的打分程序是另外写的，两边数出来的错要一样。"""
    old = json.loads((ROOT / "results/comments_exam.json").read_text(encoding="utf-8"))
    for name, key in (("关键词规则", "rules"), ("模型", "model")):
        a, b = old["scores"][name], old["sealed_scorer"][key]
        assert (a["wrong_or_missed"], a["needless"], a["opposite"], a["n"] - a["area_right"]) \
            == (b["direction_errors"], b["needless_changes"], b["opposite_direction"], b["area_errors"])
    assert old["verdict"]["pass"] and old["sealed_scorer"]["verdict"]["ship"] == "model"
    assert len(old["rows"]) == 120 and not any("text" in x for x in old["rows"])
    hot_when_cold = [x for x in old["rows"] if x["direction"] == "warmer" and x["model_said"]["direction"] == "cooler"]
    assert len(hot_when_cold) == old["scores"]["模型"]["opposite"]     # 读反的都是把嫌冷读成嫌热，说明里这么写

"""把 results/ 里的数写进网页和说明。数只从这里进去，正文里不手写。"""
import csv
import itertools
import json
import re
from pathlib import Path

from .comments import SCORE_HEAD, keyword_read, score_rows
from .config import ASK_FIRST, MIN_AREA_COUNT, SPARE
from .limits import COOLER, NONE, RAISE, WARMER, decide, next_setpoint

ROOT = Path(__file__).resolve().parents[1]
MAIN = ["全楼一个数", "每个区一个数", "速度规则", "提升树"]


def load(name):
    path = ROOT / "results" / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def load_exam():
    """考试成绩，另外数一下有几成的重开，读数本来就不高于 25 度。"""
    exam = load("exam.json")
    if exam:
        with open(ROOT / "results/exam_events.csv", encoding="utf-8", newline="") as f:
            needs = [int(r["minutes_25"]) for r in csv.DictReader(f) if not r["dropped"]]
        exam["already_cool"] = sum(n == 0 for n in needs) / len(needs)
    return exam


def pct(x, digits=1):
    return f"{100 * x:.{digits}f}%"


def one(x):
    return f"{round(x, 1) + 0.0:.1f}"                            # 加 0.0 是不让 -0.0 冒出来


def span(i):
    return f"{one(i['low'])} 到 {one(i['high'])}"


def table(head, body):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in body])


def method_rows(r, extra=()):
    out = []
    for name in [*MAIN, *extra]:
        m = r["methods"][name]
        out.append([name, one(m["mean_lead"]), pct(m["ready"]), pct(m["worst_area"]) if m["worst_area"] is not None else "次数太少"])
    return out


HEAD = ["办法", "平均提前几分钟", "准时", "最差的那个区准时"]


def judged(r, final=False):
    """判定写成一句话，过了和没过各有各的写法。final：是考试，这一段说了算。"""
    out = []
    for name, old in (("速度规则换掉每个区一个数", "每个区一个数"), ("提升树换掉速度规则", "速度规则")):
        j, new = r["judge"][name], name.split("换掉")[0]
        i = j["interval"]
        gap = (f"比{old}短 {one(i['diff'])} 分钟" if i["diff"] >= 0 else f"比{old}还长 {one(-i['diff'])} 分钟") + f"（区间 {span(i)}）"
        failed = [k for k, ok in j["checks"].items() if not ok]
        out.append(f"{new}{gap}，" + ("四条都满足，过线" if j["pass"] else "没过线：没做到“" + "”“".join(failed) + "”"))
    return "。".join(out) + (f"。按事先定的线，用**{r['chosen']}**。" if final else f"。只看这一段的话，会选**{r['chosen']}**。")


def tables():
    bits = [(0, 1)] * 5                                          # 建议调高、读数偏低、有人说冷、有人说热、要交给工程师
    return {"decide": {"".join(map(str, k)): decide(
                RAISE if k[0] else "", bool(k[1]), [{"direction": WARMER}] * k[2] + [{"direction": COOLER}] * k[3]
                + [{"direction": NONE, "needs_engineer": True}] * k[4]) for k in itertools.product(*bits)},
            "setpoint": {d: {f"{x / 2:g}": next_setpoint(x / 2, d) for x in range(32, 61)} for d in (WARMER, COOLER)}}


def page_methods():
    out = []
    exam, seen, reh = load("exam.json"), load("seen_mornings.json")["target25"], load("rehearsal.json")["main"]
    if exam:
        r = exam["target25"]
        out.append({"title": f"考试：2019 年 9 到 12 月午休后重开，{r['events']} 次", "rows": method_rows(r),
                    "note": judged(r, final=True).replace("**", "")})
    else:
        r = next(x for x in reh if x["rehearsal"] == "7到8月" and x["kind"] == "午休")
        out.append({"title": f"彩排：2019 年 7 到 8 月午休后重开，{r['events']} 次", "rows": method_rows(r),
                    "note": "彩排用来定余量，不算成绩。真正的考题（9 到 12 月的午休后重开）还没考。"})
    out.append({"title": f"2019 年 9 到 12 月早上开机，{seen['events']} 次", "rows": method_rows(seen),
                "note": "这一段在可行性试算时已经看过，只能当参考，不算考试成绩。"})
    return out


EXAMPLES = ["dev001", "dev025", "dev028", "dev033", "dev002", "dev045", "dev061", "dev059"]


def examples():
    """网页上的几条例子，和现在用的那种读法读出来的结果。模型过了线才换成模型的。"""
    with open(ROOT / "data_comments/dev.jsonl", encoding="utf-8") as f:
        text = {r["id"]: r["text"] for r in map(json.loads, f)}
    exam, dev = load("comments_exam.json"), load("comments_dev.json")
    by_model = bool(exam and exam["verdict"]["pass"] and dev)
    said = {r["id"]: r["model_said"] for r in dev["rows"]} if by_model else {i: keyword_read(text[i]) for i in EXAMPLES}
    return {"intro": "下面是练手用的留言，AI 助手写的，不是真有人说的。现在由" + ("本机小模型" if by_model else "关键词规则") + "来读，读的结果是事先存好的；读完由写死的规则决定单子变不变。",
            "examples": [{"text": text[i], "read": said[i]} for i in EXAMPLES]}


def page():
    data = {"days": load("page_data.json"), "methods": page_methods(), "comments": examples(), **tables()}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (ROOT / "templates/page.html").read_text(encoding="utf-8").replace("/*DATA*/", text)


def values():
    """说明里用到的每一个数。"""
    aug, check, trial = load("measures_august.json"), load("cold_check.json"), load("trial.json")
    reh, seen, exam = load("rehearsal.json"), load("seen_mornings.json"), load_exam()
    by = {(r["rehearsal"], r["kind"]): r for r in reh["main"]}
    lunch, morning, s = by["7到8月", "午休"], by["7到8月", "早上"], seen["target25"]
    raise_ = [r for r in aug["cold_list"] if r["advice"] == RAISE]
    look = [r for r in aug["cold_list"] if r["advice"] == "先去看一眼"]
    biggest, night = aug["kwh_by_area"][0], sum(r["night_kwh"] for r in aug["kwh_by_area"])
    top_unit = aug["night_units"][0]
    fixed = [a["plan"]["fixed"]["lead"] for a in load("page_data.json")[-1]["areas"] if a["plan"]]
    opening = [r["usual"] for r in aug["before_opening"] if r["area"] != "5楼1区"]
    v = {
        "raise_n": len(raise_), "look_n": len(look), "judged_n": len(raise_) + len(look),
        "raise_low": one(min(r["usual_reading"] for r in raise_)), "raise_high": one(max(r["usual_reading"] for r in raise_)),
        "look_low": one(min(r["usual_reading"] for r in look)), "look_high": one(max(r["usual_reading"] for r in look)),
        "look_areas": "、".join(sorted(r["area"] for r in look)),
        "below24": pct(check["kwh_by_reading_2019"]["share_below_24"], 0), "below22": pct(check["kwh_by_reading_2019"]["share_below_22"], 0),
        "nonstop": pct(aug["nonstop"]["share"], 0), "nonstop_days": f"{aug['nonstop']['area_days']:,}",
        "stayed": check["stayed"], "stayed_of": len(check["august"]), "stayed_share": pct(check["stayed_share"], 0),
        "by_luck": pct(check["by_luck"], 0), "left": "、".join(check["left"]) or "没有", "joined": "、".join(check["joined"]) or "没有",
        "others": check["others"], "others_out": check["others_stayed_out"],
        "open_low": one(min(opening)), "open_high": one(max(opening)),
        "lunch26_2019": pct(aug["after_lunch_stop_2019"]["still_26"], 0), "lunch_stops_2019": f"{aug['after_lunch_stop_2019']['stops']:,}",
        "lunch26_all": pct(aug["after_lunch_stop_all"]["still_26"], 0), "lunch_rise": one(aug["after_lunch_stop_2019"]["rise_30"]),
        "f1_share": pct(biggest["share"], 0), "f1_area": biggest["area"], "f1_night_share": pct(biggest["night_kwh"] / night, 0),
        "f1_night_kw": one(biggest["night_kw"]), "f1_office_kw": one(biggest["office_kw"]), "f1_unit": top_unit["unit"],
        "f1_nights": top_unit["nights_on"], "f1_kwh": one(top_unit["kwh_per_night"]), "night_n": len(aug["night_units"]),
        "night_other": len([u for u in aug["night_units"] if u["area"] == "2楼2区"]),
        "trial_visible": trial["six_against_six"], "trial_swap": trial["six_against_six_swapped"],
        "trial_10": pct(trial["seen_at_10"], 0), "trial_swap_10": pct(trial["swapped_seen_at_10"], 0), "trial_all": trial["more_areas"]["22"],
        "trial_windows": trial["windows"], "trial_false": pct(trial["false_alarm"]),
        "trial_raise": "、".join(trial["groups"]["raise"]), "trial_leave": "、".join(trial["groups"]["leave"]),
        "seen_events": f"{s['events']:,}", "seen_days": s["days"],
        "seen_area": one(s["methods"]["每个区一个数"]["mean_lead"]), "seen_rule": one(s["methods"]["速度规则"]["mean_lead"]),
        "seen_rule_ready": pct(s["methods"]["速度规则"]["ready"]), "seen_evening": one(s["methods"]["头天傍晚估"]["mean_lead"]),
        "seen_longest": one(s["methods"]["最近最长一次"]["mean_lead"]), "seen_longest_ready": pct(s["methods"]["最近最长一次"]["ready"]),
        "seen_trees": one(s["methods"]["提升树"]["mean_lead"]), "seen_gap": one(s["judge"]["速度规则换掉每个区一个数"]["interval"]["diff"]),
        "seen_table": table(HEAD, method_rows(s, ("最近最长一次", "头天傍晚估"))), "seen_judged": judged(s),
        "reh_events": lunch["events"], "reh_table": table(HEAD, method_rows(lunch, ("最近最长一次",))), "reh_judged": judged(lunch),
        "reh_rule": one(lunch["methods"]["速度规则"]["mean_lead"]), "reh_area": one(lunch["methods"]["每个区一个数"]["mean_lead"]),
        "reh_evening": one(morning["methods"]["头天傍晚估"]["mean_lead"]), "reh_morning_rule": one(morning["methods"]["速度规则"]["mean_lead"]),
        "level_area": one(lunch["methods"]["每个区一个数"]["levelled"]["mean_lead"]), "level_rule": one(lunch["methods"]["速度规则"]["levelled"]["mean_lead"]),
        "gap26_lunch": one(next(r for r in reh["target26"] if r["kind"] == "午休")["judge"]["速度规则换掉每个区一个数"]["interval"]["diff"]),
        "gap26_seen": one(seen["target26"]["judge"]["速度规则换掉每个区一个数"]["interval"]["diff"]),
        "later_morning": reh["later_by_ten"]["早上"]["extra_minutes"], "later_lunch": reh["later_by_ten"]["午休"]["extra_minutes"],
        "cold_table": table(["区", "平时读数", "几乎没停的日子", "建议"], [[r["area"], f"{one(r['usual_reading'])} 度", pct(r["nonstop_share"], 0), r["advice"] + ("，可能是设备间，先问" if r["area"] in ASK_FIRST else "")]
                             for r in sorted(raise_ + look, key=lambda r: (r["advice"] != RAISE, r["usual_reading"]))]),
        "night_table": table(["区", "机器", "28 晚里几晚", "每晚几小时", "每晚几千瓦时"], [[u["area"], u["unit"], u["nights_on"], u["usual_hours"], u["kwh_per_night"]]
                              for u in aug["night_units"]]),
        "tests": (load("mutation_check.json") or {}).get("tests", "?"),
        "quick": min(fixed) - SPARE, "slow": max(fixed) - SPARE,
        "recount_starts": f"{load('recount.json')['starts']:,}", "new_faults": load("new_faults.json")["total"], "new_caught": load("new_faults.json")["caught_when_frozen"],
        "mutants": (load("mutation_check.json") or {}).get("total", "?"), "caught": (load("mutation_check.json") or {}).get("caught", "?"),
    }
    v.update(exam_values(exam, v))
    v.update(comment_values([(t, r) for t, r in (("**练手一，AI 助手写的 64 条**（规则和提示词照着它们改过，所以偏高）", load("comments_dev.json")),
                                                 ("**练手二，另一个模型 gemma3:4b 写的 40 条**（AI 助手逐条核对过答案；规则和提示词也看过它们，同样偏高）", load("comments_dev2.json"))) if r],
                            load("comments_exam.json")))
    return v


def exam_values(exam, v):
    if not exam:
        return {
            "exam_gap": "?",
            "headline_body": f"7 到 8 月的彩排里，看着读数算，平均提前 {v['reh_rule']} 分钟就够，每个区写死一个数要 {v['reh_area']} 分钟；正式的考题封着，还没考。",
            "exam_block": "**还没考。** 考题是 2019 年 9 月 1 日到 12 月 27 日午休后的重开。代码冻结以后，由另一个没参与开发的 AI 助手跑一次 `scripts/final_exam.py --exam`，成绩会自动写进这里。",
            "headline_en": f"In the July–August rehearsal a simple speed rule needed {v['reh_rule']} minutes of lead time on average, against {v['reh_area']} for a fixed lead per area; the sealed exam (lunch restarts, September to December) has not been run yet."}
    r = exam["target25"]
    rule, area = r["methods"]["速度规则"], r["methods"]["每个区一个数"]
    judge = r["judge"]["速度规则换掉每个区一个数"]
    gap, gone = one(judge["interval"]["diff"]), exam["dropped"]
    few = [f"{a}（{x['n']} 次）" for a, x in rule["areas"].items() if x["n"] < MIN_AREA_COUNT]
    why = "" if judge["pass"] else "，没到事先定的 5 分钟" if not judge["checks"]["至少短 5 分钟"] else "，没过事先定的线"
    use = "写死的数" if r["chosen"] == "每个区一个数" else r["chosen"]
    notes = [f"一共找到 {exam['found']:,} 次重开。去掉 5楼1区 {gone.get('温度计不可信', 0)} 次（温度计不可信）、缺温度读数的 {gone.get('温度读数缺了', 0)} 次、先吹风的 {gone.get('先吹风后制冷', 0)} 次。",
             "2 楼的三个区中午不停机，不在考题里；6 楼的数据到 10 月 22 日为止。" + (f"{'、'.join(few)}次数不到 20，只列出来，不判。" if few else ""),
             f"为什么没拉开：{pct(exam['already_cool'], 0)} 的重开，读数本来就不高于 25 度，写死的数平均也只要 {one(area['mean_lead'])} 分钟，能缩短的本来就不多。" if gap and not judge["pass"] else "",
             f"换成 26 度，规则短 {one(exam['target26']['judge']['速度规则换掉每个区一个数']['interval']['diff'])} 分钟，结论一样。" if exam["target26"]["chosen"] == r["chosen"] else "换成 26 度，结论不一样。"]
    never = f"另有 {r['never_cooled']} 次 60 分钟还没降到 25 度，早几分钟开解决不了，没有算进准时的比例；算进去的话，速度规则准时 {pct(rule['ready_counting_never'])}，每个区一个数 {pct(area['ready_counting_never'])}。" if r["never_cooled"] else "每一次都在 60 分钟内降到了 25 度。"
    level = f"把四种办法统一加减几分钟、都拉平到 95% 准时，每个区一个数是 {one(area['levelled']['mean_lead'])} 分钟，速度规则是 {one(rule['levelled']['mean_lead'])} 分钟。" if area["levelled"] and rule["levelled"] else ""
    return {
        "headline_body": f"考题是 9 到 12 月 {r['events']:,} 次午休后重开，只考了一次。每个区写死一个提前量，平均 {one(area['mean_lead'])} 分钟，准时 {pct(area['ready'])}；看着读数算的速度规则平均 {one(rule['mean_lead'])} 分钟，准时 {pct(rule['ready'])}，短 {gap} 分钟{why}，所以单子上用{use}。",
        "exam_block": f"2019 年 9 月 1 日到 12 月 27 日，午休后重开，{r['events']:,} 次，{r['days']} 天，{r['areas']} 个区。代码冻结以后只跑了一次，由另一个没参与开发的 AI 助手来跑。\n\n"
                      + table(HEAD, method_rows(r, ("最近最长一次",))) + f"\n\n{judged(r, final=True)}\n\n" + "\n".join(f"- {x}" for x in [level + never, *notes] if x),
        "exam_gap": gap,
        "headline_en": f"The sealed test was {r['events']:,} restarts after the lunch stop (September to December 2019, run once). A fixed lead per area needed {one(area['mean_lead'])} minutes on average and was ready on time in {pct(area['ready'])} of cases; a rule based on the current reading needed {one(rule['mean_lead'])} minutes and was ready in {pct(rule['ready'])}. "
                       + (f"The {gap}-minute gap missed the 5-minute mark set beforehand, so the list keeps the fixed leads." if not judge["checks"]["至少短 5 分钟"] else f"The gap was {gap} minutes. The list uses: {'the rule' if judge['pass'] else 'the fixed leads'}.")}


def comment_values(devs, exam):
    """留言这一段。练手的成绩和考试的成绩分开写，过没过线各有各的写法。"""
    head = ("留言先变成四样东西，每一样都从固定的单子里挑：哪个区，想暖一点还是凉一点（或者都不是），语气重不重，要不要交给工程师。"
            "比两种读法：**关键词规则**，和本机小模型 qwen3.5:4b。模型只答写留言的人觉得冷还是热，往哪边调由程序换算；"
            "它不写度数，也不决定改不改。说的区在留言里找不到就作废，答的不在单子上就不改温度、交给工程师。\n\n")
    if not devs:
        return {"comment_block": head + "还没有比出结果，先用关键词规则。", "model_slips": "?", "rule_slips": "?", "asked_n": "?"}
    parts = [head]
    for title, r in devs:
        parts.append(f"{title}\n\n{table(SCORE_HEAD, score_rows(r))}\n\n")
    if not exam:
        parts.append("**考题还没考。** 另有 120 条由另一个 AI 助手照卡片写的留言封着，写规则和提示词的时候没有看过。及格线事先定好：模型弄错或漏掉的方向不超过关键词规则的一半，"
                     "而且不该动却动了的最多 2 条，才换成模型；不然就用关键词规则。在考出来以前，网页上用的是关键词规则。")
        return {"comment_block": "".join(parts).rstrip(), "model_slips": "?", "rule_slips": "?", "asked_n": "?"}
    v, model, rules = exam["verdict"], exam["scores"]["模型"], exam["scores"]["关键词规则"]
    failed = [k for k, ok in v["checks"].items() if not ok]
    by = exam["by_kind"]
    slips = lambda who, kind: by[kind][who]["wrong_or_missed"]                      # noqa: E731
    parts.insert(1, f"**考试**（{exam['n']} 条，冻结以后只考了一次。留言是另一个 AI 助手照事先定好的卡片写的，它没看过规则和提示词，写规则和提示词的 AI 助手也没看过这些留言）\n\n"
                 f"{table(SCORE_HEAD, score_rows(exam))}\n\n弄错或漏掉方向的，关键词规则 {rules['wrong_or_missed']} 条，模型 {model['wrong_or_missed']} 条。"
                 + ("两条线都过了，换成模型。" if v["pass"] else "没过线：没做到“" + "”“".join(failed) + "”。所以用关键词规则。")
                 + f"\n\n- 差别全在绕着说的话上：直说的 {by['直说']['模型']['asked']} 条，规则错 {slips('关键词规则', '直说')} 条，模型错 {slips('模型', '直说')} 条；绕着说的 {by['绕着说']['模型']['asked']} 条，规则错 {slips('关键词规则', '绕着说')} 条，模型错 {slips('模型', '绕着说')} 条。\n"
                 f"- 模型读反了 {model['opposite']} 条，都是把嫌冷读成嫌热。这栋楼的区平时读数都偏低，碰到有人说热一律交给工程师，所以不会照着读反的话去改温度。\n"
                 f"- 区读错的 {model['n'] - model['area_right']} 条，都是错别字（“六搂”“6lou”）或者“6-5”这样的写法。程序认不出就留空，回头问一句是哪里。\n"
                 "- 写留言、写规则的是同一种 AI 助手，用词习惯可能相近；120 条也不是真有人说的。设备漏水、有响声、一条里说到两个区，这几种没有考。作者自己还没有标过。\n\n")
    return {"comment_block": "".join(parts).rstrip(), "model_slips": model["wrong_or_missed"], "rule_slips": rules["wrong_or_missed"], "asked_n": model["asked"]}


def fill(text, v):
    def swap(m):
        if m[1] not in v:
            raise KeyError(f"说明里有不认识的名字：{m[1]}")
        return str(v[m[1]])
    return re.sub(r"\{\{(\w+)\}\}", swap, text)


def outputs():
    """{要写的文件: 内容}"""
    v = values()
    out = {ROOT / "docs/index.html": page(), ROOT / "README.md": fill((ROOT / "templates/README.md").read_text(encoding="utf-8"), v)}
    for name in ("requirement", "manager-one-page", "metrics", "trial-plan"):
        out[ROOT / f"docs/{name}.md"] = fill((ROOT / f"templates/{name}.md").read_text(encoding="utf-8"), v)
    return out

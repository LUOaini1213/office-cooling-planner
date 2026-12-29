"""读一条留言：哪个区，想暖一点还是凉一点，语气重不重，要不要交给工程师。

两种读法，输出一样：keyword_read 是关键词规则，model_read 是本机小模型。都不写度数，也不决定改不改，
改不改由 limits.py 里写死的规则定。

输出 {"area": "5楼2区" 或 None, "direction": "warmer" / "cooler" / "none",
      "strength": "mild" / "strong" / None, "needs_engineer": True / False}
direction 说的是希望温度往哪边走：嫌冷是 warmer，嫌热是 cooler。自相矛盾、和温度无关、已经合适，都是 none。
needs_engineer：留言自相矛盾，或者说空调本身有毛病（漏水、响、有味）。
"""
import hashlib
import json
import re
import urllib.request

from .limits import COOLER, NONE, WARMER

FLOORS, ZONES = range(1, 8), range(1, 6)
AREAS = [f"{f}楼{z}区" for f in FLOORS for z in ZONES]
MILD, STRONG = "mild", "strong"
DIGIT = {c: i + 1 for i, c in enumerate("一二三四五六七")} | {"两": 2, "二": 2} | {str(i): i for i in range(1, 8)}
AREA = re.compile(r"([一二两三四五六七1-7])\s*(?:楼|层|[Ff])(?:的|，|,|\s|-)*(?:第)?\s*([一二两三四五1-5])\s*(?:号)?\s*(?:区|分区|[Zz])")


def find_area(text):
    m = AREA.search(text)
    return f"{DIGIT[m[1]]}楼{DIGIT[m[2]]}区" if m else None


# ---------- 关键词规则 ----------
# 一共四步：拿掉容易看错的词；看是不是说正合适；看有没有提要求；看有没有说感受。两边都有就是自相矛盾。
DECOYS = (r"天气.{0,5}(热|冷|凉)|(?<![今昨前整每白夏冬聊半])天(太|好|很|这么)?(热|冷|凉)|(外面|室外|外头|路上).{0,4}(热|冷|凉)|(饭|菜|外卖|咖啡|茶|汤|早餐|午餐|盒饭).{0,4}(热|冷|凉)|热度|冷落|寒假|心寒|心凉"
          r"|热搜|热情|热闹|热线|热门|热心|热点|热爱|热播|热帖|热销|热狗|热身|加热|预热|发热(?!水)|热敷|热水(?!袋)|水温.{0,8}(冷|热)+|热(不了|一下|个)?(饭|菜|豆浆|牛奶|咖啡)"
          r"|冷餐|冷饮|冷水|冷门|冷静|冷清|冷笑话|冷场|冷战|冷知识|冷链|冷冻|冷藏|冷不丁"
          r"|冰箱(?=坏|不|里|满|没|门|该|的)|冰(水|块|可乐|咖啡|美式|淇淋|棒|镇|的)")
FINE = r"不冷也?不热|(正|很|挺|刚)(合适|舒服|好)|刚刚好|挺好的|温度合适"
MACHINE = r"空调|冷气|风口|出风|风机|温控|遥控"
FAULT = r"漏水|滴水|异响|嗡嗡|噪音|噪声|很吵|吵得|咔咔|霉味|异味|怪味|臭味|冒烟|不出风|坏了|没反应|遥控"
NOT_AIR = r"声音|音量|音响|音乐|灯|屏幕|字体|水龙头"           # 说的是这些东西的“开大、关小、调高、调低”，不算
WANT_COOLER = [                                                     # 话里的意思是嫌热
    r"不够(冷|凉)", r"(不|没|没有)(怎么)?(制冷|凉快|冷气)", r"感觉不到(冷气|凉)", r"冷气.{0,4}(不足|不够|没有)",
    r"(调|开|降|再)(得)?(低|凉)", r"降(一)?(点|些|下)?温", r"(低|凉)(一)?(点|些|度|两度)(吧|吗|嘛|好)?$",
    r"(开|调)(得)?(大|强)(一)?(点|些)", r"要(开|调)大", r"空调.{0,8}(没开|没有开|不开|打开|开一下|开开)",
    r"(风|出风)(量)?(太|有点|好)?小", r"温度.{0,4}(太|有点|偏|过|好|很)高", r"偏高"]
WANT_WARMER = [                                                     # 话里的意思是嫌冷
    r"不(够)?暖和?", r"(还|更)暖和", r"暖气", r"(调|开|升|再)(得)?(高|暖)", r"(高|暖)(一)?(点|些)(吧|吗|嘛|好)?$", r"升(一)?(点|些|下)?温",
    r"(关|开|调)(得)?小", r"(关掉?|关一下|别开|少开|关了)(一会儿)?(空调|冷气)", r"(空调|冷气).{0,6}(关掉|关一下|关了吧|关一会)",
    r"(空调|冷气|风).{0,6}(太足|很足|好足|太大|太猛|太强|太冲)", r"开(得)?太(大|足|低)", r"温度.{0,6}(太|有点|偏|过|好|很)?低"]
HOT = (r"热|闷|汗|蒸笼|桑拿|火炉|烤|火焰山|扇风|扇子|风扇|扇扇|中暑|晒|(想|得|都|要|把)?.{0,2}脱(外套|衣服)|(外套|衣服).{0,2}脱|粘身|黏糊|粘糊|黏腻|蒸锅|湿透|后背.{0,4}湿"
       r"|[透喘]不过气|解开?(扣子|领口|领带)|冰袋|赤膊|卷起?袖子"
       r"|拧出水|贴(在|到)?(背|身)|粘在|妆都?花|(快|要)(化|熟)了|蒸(包子|熟)|当扇|昏昏沉沉|口干")
COLD = (r"冷(?!气)|凉(?!快|爽)|冻|冰|寒|飕飕|嗖嗖|发抖|打颤|哆嗦|外套|毛衣|毯|披肩|披(着|上|件)|围巾|羽绒|棉袄|大衣|秋裤|手套|裹|僵|搓手|捂|鸡皮疙瘩|缩成|缩着"
        r"|喷嚏|鼻涕|感冒|着凉|暖宝宝|热水袋|姜茶|吹得?.{0,2}(头|脖子|肩膀|膝盖|关节).{0,2}(疼|痛)|(头|膝盖|关节).{0,3}(疼|痛)|多穿|加(件)?衣服"
        r"|北极|南极|冬天|雪地|企鹅|暖手|暖一?暖|晒晒?太阳|保温杯|帽子|电热毯|没知觉|不听使唤|牙齿打|挡(着|住)?(风|出风)|风口.{0,8}(挡|堵|遮)|起雾|(直|对着我|对着头|对着人|猛)吹")
HEAVY = (r"太|很|好(冷|热|闷|冰)|真(是)?(冷|热|闷)|这么|非常|特别|死|昏|崩溃|受不了|不行|要命|极|实在|冰箱|冰窖|北极|蒸笼|蒸锅|桑拿|火炉|烤|发抖|打颤|哆嗦|僵|毛衣|羽绒|棉袄|外套|披上|裹|湿|冒汗|疼|痛")


def keyword_read(text):
    area, left = find_area(text), re.sub(DECOYS, " ", text)
    fault = bool(re.search(MACHINE, left) and re.search(FAULT, left))
    quiet = {"area": area, "direction": NONE, "strength": None, "needs_engineer": fault}
    if re.search(FINE, left):
        return quiet
    hot = False
    left, no_lower = re.subn(r"别.{0,5}(往下调|调低|降温|降了|开低)", " ", left)
    cold = no_lower > 0
    if not re.search(NOT_AIR, left):
        for pattern in WANT_COOLER:
            left, n = re.subn(pattern, " ", left)
            hot = hot or n > 0
        for pattern in WANT_WARMER:
            left, n = re.subn(pattern, " ", left)
            cold = cold or n > 0
    left = re.sub(r"(不|没|没有|没那么|不算|不怎么|不是)(很|太|那么)?(冷|热|凉|闷)", " ", left)
    left = left.replace("热水袋", "暖宝宝")
    hot = hot or bool(re.search(HOT, re.sub(r"晒晒?太阳", " ", left)))    # “太阳晒”是热，“去晒太阳”是冷
    left = re.sub(r"脱(掉|了)?(外套|衣服)|(外套|衣服).{0,2}脱", " ", left)    # 想脱外套是热，不是冷
    cold = cold or bool(re.search(COLD, left))
    if hot and cold:
        return {**quiet, "needs_engineer": True}
    if not hot and not cold:
        return quiet
    return {**quiet, "direction": COOLER if hot else WARMER, "strength": STRONG if re.search(HEAVY, text) else MILD}


# ---------- 本机小模型 ----------
# 模型只回答“写留言的人觉得冷还是热”。往暖调还是往凉调，由下面的 FEELING 表换算：
# 第一版让模型自己选 warmer 或 cooler，它常常听懂了冷、却选了 cooler。
MODEL = "qwen3.5:4b"
URL = "http://127.0.0.1:11434/api/chat"
FEELING = {"冷": WARMER, "热": COOLER, "又冷又热": NONE, "正好": NONE, "没提冷热": NONE}
SCHEMA = {"type": "object", "required": ["area", "feeling", "strong", "broken"], "properties": {
    "area": {"type": "string", "enum": [*AREAS, "没说"]},
    "feeling": {"type": "string", "enum": list(FEELING)},
    "strong": {"type": "boolean"},
    "broken": {"type": "boolean"}}}
PROMPT = """你帮空调工程师读办公楼里的留言。先想清楚：写留言的人，现在身上觉得冷，还是觉得热？只按下面的单子选，不要解释。

area：留言里说的区，写成“3楼2区”这样。没有同时说清哪一楼和哪个区，就写“没说”，不要猜。

feeling：
- 冷：嫌冷。说冷、说凉、说温度低；说冷气太足、风太大、空调开太大；想把空调关小、把温度调高；说这里像冰箱、像冬天；要穿外套、穿毛衣、盖毯子、抱热水袋；手僵、哆嗦、被吹得头疼；觉得外面比屋里暖和。
- 热：嫌热。说热、说闷、说温度高；说不够凉、冷气不足、像没开空调；想把空调开大、把温度调低；说这里像蒸笼、像烤箱；出汗、扇风、想脱外套。
- 又冷又热：同一条里有冷也有热，或者有人要高有人要低，看不出该往哪边调。
- 正好：说现在合适，不用动。
- 没提冷热：说的是别的事。只说外面天气热不热、饭菜饮料凉不凉，或者“热水”“热心”“冷门”这样的词，都不是在说屋里身上的冷热。

strong：语气重（太、很、死了、受不了），或者已经穿外套、盖毯子、手僵、汗湿了，就选 true。不然选 false。
broken：说空调本身坏了、漏水、滴水、有响声、有怪味，选 true。说的是别的东西坏了，选 false。

例子：
“2楼3区开会冻得直哆嗦” → {"area":"2楼3区","feeling":"冷","strong":true,"broken":false}
“冷气能不能关小一些” → {"area":"没说","feeling":"冷","strong":false,"broken":false}
“3楼3区的温度偏低” → {"area":"3楼3区","feeling":"冷","strong":false,"broken":false}
“能凉快一点就好了” → {"area":"没说","feeling":"热","strong":false,"broken":false}
“7楼3区衣服都湿透了” → {"area":"7楼3区","feeling":"热","strong":true,"broken":false}
“1楼4区他喊热我嫌冷” → {"area":"1楼4区","feeling":"又冷又热","strong":false,"broken":false}
“复印纸用完了” → {"area":"没说","feeling":"没提冷热","strong":false,"broken":false}
“6楼3区空调一直滴水” → {"area":"6楼3区","feeling":"没提冷热","strong":false,"broken":true}"""
SAFE = {"area": None, "direction": NONE, "strength": None, "needs_engineer": True}


def prompt_mark():
    """提示词和单子的指纹。改过提示词，以前存的回答就不能再用。"""
    return hashlib.sha256((MODEL + PROMPT + json.dumps(SCHEMA, ensure_ascii=False)).encode()).hexdigest()[:12]


def check(answer, text):
    """程序检查模型说的话，再换算成统一的四样。看不懂的，不改温度，交给工程师。"""
    if not isinstance(answer, dict) or answer.get("feeling") not in FEELING:
        return dict(SAFE)
    area = answer.get("area")
    if area not in AREAS or area != find_area(text):
        area = None                                              # 留言里没写，是模型猜的
    direction = FEELING[answer["feeling"]]
    return {"area": area, "direction": direction,
            "strength": None if direction == NONE else STRONG if answer.get("strong") is True else MILD,
            "needs_engineer": answer["feeling"] == "又冷又热" or answer.get("broken") is True}


def ask(text, timeout=300):
    """问一次本机模型，返回原话。不联网。"""
    body = {"model": MODEL, "stream": False, "think": False, "format": SCHEMA, "keep_alive": "5m",
            "options": {"temperature": 0, "seed": 0, "num_predict": 80, "num_ctx": 2048},
            "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": f"留言：“{text}”"}]}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["message"]["content"]


def model_read(text, raw=None):
    raw = ask(text) if raw is None else raw
    try:
        return check(json.loads(raw), text)
    except json.JSONDecodeError:
        return dict(SAFE)


# ---------- 打分 ----------
def tidy(gold):
    """标准答案的写法可能不一样，先统一：区可以写 5-2、5F2区、floor 5 area 2；程度可以写 1、2、3 或中文。"""
    area = gold.get("area")
    if area not in (None, "", "null", "none", "没说"):
        n = re.findall(r"[1-7]", "".join(str(DIGIT.get(c, c)) for c in str(area)))
        area = f"{n[0]}楼{n[1]}区" if len(n) >= 2 else None
    else:
        area = None
    direction = {"嫌冷": WARMER, "嫌热": COOLER, "暖": WARMER, "凉": COOLER, None: NONE, "": NONE, "null": NONE}.get(
        gold.get("direction"), gold.get("direction"))
    if direction not in (WARMER, COOLER, NONE):
        raise ValueError(f"看不懂的方向：{gold.get('direction')}")
    strength = {"slight": MILD, "weak": MILD, "light": MILD, "轻": MILD, "1": MILD, "medium": MILD, "moderate": MILD, "中": MILD, "2": MILD,
                "heavy": STRONG, "severe": STRONG, "重": STRONG, "3": STRONG}.get(str(gold.get("strength")), gold.get("strength"))
    return {"area": area, "direction": direction, "strength": strength if direction != NONE and strength in (MILD, STRONG) else None,
            "needs_engineer": bool(gold.get("needs_engineer"))}


def grade(golds, reads):
    """golds、reads 一一对应。needless 是“本来不该动，却给了方向”。"""
    golds = [tidy(g) for g in golds]
    n = len(golds)
    wrong = [i for i, (g, r) in enumerate(zip(golds, reads)) if g["direction"] != r["direction"]]
    needless = [i for i in wrong if golds[i]["direction"] == NONE]
    asked = [i for i in range(n) if golds[i]["direction"] != NONE]
    both = [i for i in asked if i not in wrong and golds[i]["strength"]]
    return {"n": n, "asked": len(asked), "not_asked": n - len(asked),
            "wrong_direction": len(wrong), "wrong_or_missed": len([i for i in wrong if i in asked]), "needless": len(needless),
            "opposite": sum(reads[i]["direction"] not in (NONE, golds[i]["direction"]) for i in asked),
            "area_right": sum(g["area"] == r["area"] for g, r in zip(golds, reads)),
            "strength_right": sum(golds[i]["strength"] == reads[i]["strength"] for i in both), "strength_of": len(both),
            "engineer_right": sum(g["needs_engineer"] == r["needs_engineer"] for g, r in zip(golds, reads)), "wrong_ids": wrong}


def comment_verdict(rules, model):
    """事先定的线：模型弄错或漏掉的方向不超过规则的一半，而且不该动却动了的最多 2 条。规则一条都没错，就没有换的理由。"""
    fewer = model["wrong_or_missed"] < rules["wrong_or_missed"]
    checks = {"弄错或漏掉的方向不超过关键词规则的一半": fewer and model["wrong_or_missed"] <= 0.5 * rules["wrong_or_missed"],
              "不该动却动了的最多 2 条": model["needless"] <= 2}
    return {"checks": checks, "pass": all(checks.values()), "chosen": "模型" if all(checks.values()) else "关键词规则"}


# ---------- 写进说明 ----------
def score_rows(result):
    out = []
    for name in ("关键词规则", "模型"):
        s = result["scores"][name]
        out.append([name, f"{s['wrong_or_missed']} / {s['asked']}", s["opposite"], f"{s['needless']} / {s['not_asked']}",
                    f"{s['area_right']} / {s['n']}", f"{s['strength_right']} / {s['strength_of']}", f"{s['engineer_right']} / {s['n']}"])
    return out


SCORE_HEAD = ["谁读的", "弄错或漏掉方向", "其中读反了", "不该动却动了", "区读对", "程度读对", "要不要交给工程师读对"]

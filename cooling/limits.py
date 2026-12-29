"""设定温度一天能改多少，几条意见碰到一起听谁的。全是写死的规则，不经过模型。"""
LOW, HIGH = 24, 27          # 只往这个范围里走
STEP = 1                    # 一天最多改 1 度

WARMER, COOLER, NONE = "warmer", "cooler", "none"
RAISE = "建议调高"          # 太冷名单里两个迹象都有的


def next_setpoint(now, direction):
    """现在设 now 度，想暖一点或凉一点，明天设几度。返回 (度数, 说明)。"""
    if direction not in (WARMER, COOLER, NONE):
        raise ValueError(direction)
    if now is None:
        return None, "先填现在的设定温度"
    if direction == NONE:
        return now, "不改"
    if direction == WARMER:
        if now >= HIGH:
            return now, f"已经到上限 {HIGH} 度，不改，交给工程师"
        new = min(HIGH, now + STEP)
        return new, f"还没到 {LOW} 度，明天再调" if new < LOW else "改一次，先看一天"
    if now <= LOW:
        return now, f"已经到下限 {LOW} 度，不改，交给工程师"
    new = max(LOW, now - STEP)
    return new, f"还高于 {HIGH} 度，明天再调" if new > HIGH else "改一次，先看一天"


def decide(cold_advice, reads_cold, comments):
    """一个区一天只出一个意见。拿不准的一律不改，交给工程师。

    cold_advice 是太冷名单上写的，reads_cold 是平时读数是不是偏低，
    comments 是读懂了的留言：[{"direction":…, "needs_engineer":…}]。返回 {"direction", "to_engineer", "why"}。
    """
    def engineer(why):
        return {"direction": NONE, "to_engineer": True, "why": why}
    wants = {c["direction"] for c in comments} - {NONE}
    if any(c.get("needs_engineer") for c in comments):
        return engineer("有留言自相矛盾，或者说的是设备有毛病")
    if len(wants) == 2:
        return engineer("有人说冷，有人说热")
    if wants == {COOLER}:
        if reads_cold:
            return engineer("平时读数偏低，可是有人说热")
        return {"direction": COOLER, "to_engineer": False, "why": "有人说热"}
    if wants == {WARMER}:
        return {"direction": WARMER, "to_engineer": False, "why": "有人说冷" + ("，平时读数也偏低" if reads_cold else "")}
    if cold_advice == RAISE:
        return {"direction": WARMER, "to_engineer": False, "why": "读数偏低，大压缩机几乎不停"}
    return {"direction": NONE, "to_engineer": False, "why": ""}

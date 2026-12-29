"""让另一个本机模型（gemma3:4b）照卡片写第二批练手的留言。它没见过关键词表和提示词。

    python scripts/make_dev_messages.py     # 写进 data_comments/dev_by_gemma_raw.jsonl，断了接着写

卡片先定好答案，再让它写。写偏了的（和卡片对不上的），由 AI 助手逐条看过以后改答案或去掉，
结果是 data_comments/dev_by_gemma.jsonl。这一批也是练手用的，不是考题。
"""
import json
import urllib.request

from _path import ROOT

OUT = ROOT / "data_comments/dev_by_gemma_raw.jsonl"
PLACES = ["3楼2区", "7楼1区", "5楼4区", None, "4楼1区", "6楼5区", "2楼4区", None, "3楼1区", "4楼5区", "7楼4区", "6楼2区"]
WHO = ["年轻的程序员", "爱唠叨的老员工", "很客气的行政", "说话很冲的销售", "刚来的实习生", "喜欢用口头语的设计师"]
ASK = {
    ("直说", "warmer"): "这个人觉得办公室冷，直接说出来",
    ("直说", "cooler"): "这个人觉得办公室热，直接说出来",
    ("绕着说", "warmer"): "这个人觉得办公室冷，但是不许出现“冷”“凉”“冻”“温度”这几个字，用身体感觉、穿着或者动作来说",
    ("绕着说", "cooler"): "这个人觉得办公室热，但是不许出现“热”“闷”“温度”这几个字，用身体感觉、穿着或者动作来说",
    ("自相矛盾", "none"): "这条留言里同时有觉得冷的和觉得热的，两边说法打架，看不出到底该调高还是调低",
    ("和温度无关", "none"): "说的是办公室里别的小事，和冷热、空调都没有关系，话里可以带“热”或“冷”字（比如热水、冷门、热心）",
}
CARDS = [(*key, PLACES[(i * 5 + k) % 12], WHO[(i + k) % 6]) for k, key in enumerate(ASK) for i in range({"直说": 7, "绕着说": 9}.get(key[0], 8))]


def write(kind_direction, place, who):
    where = f"留言里要写明地点“{place}”。" if place else "留言里不要写是几楼哪个区。"
    prompt = f"你扮演办公楼里的一个人：{who}。{ASK[kind_direction]}。{where}写一条发给物业的留言，一句到两句，口语，不超过 40 个字。只写留言本身。"
    body = {"model": "gemma3:4b", "prompt": prompt, "stream": False, "keep_alive": "2m", "options": {"temperature": 0.9, "seed": len(prompt)}}
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["response"].strip().strip("“”\"")


def main():
    done = {json.loads(x)["id"] for x in open(OUT, encoding="utf-8")} if OUT.exists() else set()
    for i, (kind, direction, place, who) in enumerate(CARDS):
        name = f"g{i + 1:03d}"
        if name in done:
            continue
        row = {"id": name, "kind": kind, "area": place, "direction": direction, "text": write((kind, direction), place, who)}
        with open(OUT, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(row["id"], row["text"], flush=True)


if __name__ == "__main__":
    main()

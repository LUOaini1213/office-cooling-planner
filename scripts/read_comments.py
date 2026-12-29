"""关键词规则和本机小模型各读一遍留言，和标准答案比。模型的原话逐条存盘，断了接着跑。

    python scripts/read_comments.py dev [最多跑几秒]                       # 练手的留言，AI 助手写的
    python scripts/read_comments.py dev2 [最多跑几秒]                      # 练手的留言，另一个模型写的
    python scripts/read_comments.py exam 留言.jsonl [答案.jsonl] [最多跑几秒]   # 考试，冻结以后由考官跑

每行一条：{"id": …, "text": …}，标准答案是同一行或另一个文件里的 area、direction、strength、needs_engineer
（也可以放在 "gold" 或 "expected" 里面）。没有 kind 也能跑，有的话分类报。
返回 75 是时间到了还没跑完，再跑一次同样的命令就接着来。模型要先用 Ollama 装好 qwen3.5:4b。
"""
import json
import sys
import time

from _path import ROOT
from cooling.comments import MODEL, ask, comment_verdict, grade, keyword_read, model_read, prompt_mark

RESULTS = ROOT / "results"


def read_jsonl(path):
    return [json.loads(line) for line in open(path, encoding="utf-8-sig") if line.strip()]


def with_answers(rows, answers=None):
    """把留言和答案按 id 配好。答案可能在同一行，也可能在 gold / expected 里，也可能在另一个文件。"""
    extra = {str(a["id"]): a for a in answers or []}
    out = []
    for r in rows:
        a = {**r, **extra.get(str(r["id"]), {})}
        inner = a.get("gold") or a.get("expected") or a.get("answer") or {}
        a = {**a, **inner} if isinstance(inner, dict) else a
        if "direction" not in a:
            raise SystemExit(f"{r['id']} 没有标准答案")
        out.append({"id": str(r["id"]), "text": r["text"], "kind": a.get("kind") or a.get("type") or a.get("category"), **{
            k: a.get(k) for k in ("area", "direction", "strength", "needs_engineer")}})
    return out


def run(rows, raw_path, stop_at):
    """逐条问模型。留言和提示词都没变的，用存好的回答。"""
    mark = prompt_mark()
    kept = [r for r in read_jsonl(raw_path) if r["prompt"] == mark] if raw_path.exists() else []
    raw = {r["id"]: r for r in kept}
    raw_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept), encoding="utf-8", newline="\n")
    for r in rows:
        if r["id"] in raw and raw[r["id"]]["text"] == r["text"]:
            continue
        if time.time() > stop_at:
            return None
        t = time.time()
        raw[r["id"]] = {"id": r["id"], "text": r["text"], "prompt": mark, "raw": ask(r["text"]), "seconds": round(time.time() - t, 1)}
        with open(raw_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(raw[r["id"]], ensure_ascii=False) + "\n")
        print(r["id"], raw[r["id"]]["seconds"], "秒", flush=True)
    return raw


def report(rows, raw):
    reads = {"关键词规则": [keyword_read(r["text"]) for r in rows], "模型": [model_read(r["text"], raw[r["id"]]["raw"]) for r in rows]}
    out = {"model": MODEL, "n": len(rows), "scores": {k: grade(rows, v) for k, v in reads.items()}, "by_kind": {}}
    for kind in dict.fromkeys(r["kind"] for r in rows):
        pick = [i for i, r in enumerate(rows) if r["kind"] == kind]
        out["by_kind"][str(kind)] = {k: grade([rows[i] for i in pick], [v[i] for i in pick]) for k, v in reads.items()}
    out["verdict"] = comment_verdict(out["scores"]["关键词规则"], out["scores"]["模型"])
    out["rows"] = [{**{k: r[k] for k in ("id", "text", "kind", "area", "direction", "strength", "needs_engineer")},
                    "rules": reads["关键词规则"][i], "model_said": reads["模型"][i]} for i, r in enumerate(rows)]
    seconds = sorted(x["seconds"] for x in raw.values())
    out["seconds_middle"] = seconds[len(seconds) // 2]
    return out


def main():
    args = sys.argv[1:]
    limit = float(args.pop()) if args and args[-1].replace(".", "", 1).isdigit() else 1e9
    practice = {"dev": "dev.jsonl", "dev2": "dev_by_gemma.jsonl"}
    if len(args) == 1 and args[0] in practice:
        rows, name = with_answers(read_jsonl(ROOT / "data_comments" / practice[args[0]])), f"comments_{args[0]}"
    elif args[:1] == ["exam"] and len(args) in (2, 3):
        from final_exam import may_run
        if (RESULTS / "comments_exam.json").exists():
            sys.exit("留言已经考过一次了（results/comments_exam.json 在），不许再考")
        reason = may_run(ignore_result=True)
        if reason:
            sys.exit(reason)
        rows, name = with_answers(read_jsonl(args[1]), read_jsonl(args[2]) if len(args) == 3 else None), "comments_exam"
    else:
        sys.exit(__doc__)
    raw = run(rows, RESULTS / f"{name}_raw.jsonl", time.time() + limit)
    if raw is None:
        sys.exit(75)
    out = report(rows, raw)
    (RESULTS / f"{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for k, s in out["scores"].items():
        print(k, {x: y for x, y in s.items() if x != "wrong_ids"})
    print(out["verdict"])


if __name__ == "__main__":
    main()

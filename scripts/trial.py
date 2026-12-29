"""算试点要多大，分好两组。结果进 results/trial.json。

    python scripts/trial.py
"""
import json

from _path import ROOT
from cooling import trial

RESULTS = ROOT / "results"


def main():
    weeks = trial.read_weeks(RESULTS / "weekly_kwh_to_august.csv")
    cold = json.loads((RESULTS / "measures_august.json").read_text(encoding="utf-8"))["cold_list"]
    # 2 楼 2 区可能是设备间，不拿来试
    areas = sorted(r["area"] for r in cold if r["advice"] == "建议调高" and r["area"] != "2楼2区")
    everyone = sorted({a for w in weeks.values() for a in w} - {"1楼2区", "2楼2区"})
    pairs, pairs_all = trial.windows(weeks, areas), trial.windows(weeks, everyone)
    last8 = sorted(weeks)[-8:]
    sizes = {a: sum(weeks[w][a] for w in last8) / 8 for a in areas}
    out = {"candidates": areas, "windows": len(pairs), "first_week": str(min(weeks)), "last_week": str(max(weeks)),
           "false_alarm": round(trial.seen_share(pairs, 6, 0.0), 3),
           "seen_at_10": round(trial.seen_share(pairs, 6, 0.10), 3),
           "six_against_six": trial.smallest_visible(pairs, 6),
           "six_against_six_swapped": trial.smallest_visible(pairs, 6, swap=True),
           "swapped_seen_at_10": round(trial.seen_share(pairs, 6, 0.10, swap=True), 3),
           "more_areas": {str(2 * n): trial.smallest_visible(pairs_all, n) for n in (6, 8, 10, 11)},
           "all_areas": len(everyone), "groups": trial.groups(sizes),
           "kwh_per_day": {a: round(v, 1) for a, v in sizes.items()}}
    (RESULTS / "trial.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                                        newline="\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

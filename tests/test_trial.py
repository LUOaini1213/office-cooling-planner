from datetime import date, timedelta

import numpy as np

from cooling import trial

AREAS = [f"{i}区" for i in range(12)]


def fake_weeks(n=30, spread=0.05, seed=1):
    rng = np.random.default_rng(seed)
    return {date(2019, 1, 7) + timedelta(weeks=w): {a: 100 * float(np.exp(rng.normal(0, spread))) for a in AREAS}
            for w in range(n)}


def test_windows_need_eight_weeks_in_a_row():
    weeks = fake_weeks(9)
    assert len(trial.windows(weeks, AREAS)) == 3                  # 最后一次只剩 7 周，后四周还有 3 周，够
    for k in (4, 5, 6):
        del weeks[date(2019, 1, 7) + timedelta(weeks=k)]
    assert len(trial.windows(weeks, AREAS)) == 0


def test_no_change_is_rarely_called_a_change():
    pairs = trial.windows(fake_weeks(), AREAS)
    assert trial.seen_share(pairs, 6, 0.0) < 0.08


def test_noisier_buildings_need_bigger_drops_and_swapping_helps():
    calm, noisy = trial.windows(fake_weeks(), AREAS), trial.windows(fake_weeks(spread=0.15), AREAS)
    a, b = trial.smallest_visible(calm, 6), trial.smallest_visible(noisy, 6)
    assert a < b
    assert trial.smallest_visible(noisy, 6, swap=True) < b
    # 手算：每区四周平均的波动 0.05/2，前后差 0.05/√2，两组差 0.05/√2×√(2/6)=0.0204，乘 3.1 左右是 6%
    assert 5 <= a <= 8


def test_too_noisy_gives_none():
    assert trial.smallest_visible(trial.windows(fake_weeks(spread=2.0), AREAS), 6, tries=400) is None


def test_groups_are_pairs_of_similar_size():
    sizes = {a: 100.0 - i for i, a in enumerate(AREAS + ["多一个", "再多一个"])}
    g = trial.groups(sizes)
    assert g["pairs"][0] == ["0区", "1区"] and len(g["raise"]) == len(g["leave"]) == 6
    assert all(len({x in g["raise"] for x in p}) == 2 for p in g["pairs"])
    assert g == trial.groups(sizes)

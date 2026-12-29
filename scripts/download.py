"""下载 14 个原始数据文件（约 733 MB），逐个核对 MD5。断了能接着下，已经有且对得上的跳过。

    python scripts/download.py [最多下几秒]

文件放在 COOLING_DATA 指的文件夹里（没设就放 data/），不进仓。
来源：https://doi.org/10.6084/m9.figshare.11726517 （CC BY 4.0）
MD5 抄自 https://api.figshare.com/v2/articles/11726517 ，2026-12-29 查看。
"""
import hashlib
import sys
import time
import urllib.error
import urllib.request

from _path import RAW

BASE = "https://ndownloader.figshare.com/files/"
FILES = {
    "2018Floor1.csv": (21350142, 20552951, "3ae4902c359a74167963dff758406487"),
    "2018Floor2.csv": (21350166, 41231957, "c0fb626a0149c29fd00a0d0d06e3472d"),
    "2018Floor3.csv": (21350151, 30189495, "e1f2385af5dabefd63b1f98caf44fe18"),
    "2018Floor4.csv": (21350157, 31728415, "1397b807889337451bc0deba79dd5333"),
    "2018Floor5.csv": (21350148, 33624983, "b394e07b6f9245becc0dbc34544334c8"),
    "2018Floor6.csv": (21350154, 34206724, "e4074802fd7973a87e620a9ea1a381b6"),
    "2018Floor7.csv": (21350145, 34463915, "9ff3859e4b0fd74e142b81ddfaac50a9"),
    "2019Floor1.csv": (21350208, 40487855, "e51d1cbf5642c53656e6a4e6d997ff18"),
    "2019Floor2.csv": (21350226, 95782259, "2fa6b68e788afaf55f4395a6b918092b"),
    "2019Floor3.csv": (21350193, 77311428, "f34d43850bcb042355495b0275b5428c"),
    "2019Floor4.csv": (21350172, 76454851, "4b9d738c05555edcaadd9173c7b2e1cc"),
    "2019Floor5.csv": (21350205, 75491946, "2422f2d7864ac6889c2ad2d68a086a28"),
    "2019Floor6.csv": (21350169, 62710879, "4f2446b38b566f2c1a07bf0e44587b42"),
    "2019Floor7.csv": (21350217, 78867512, "05b7920ed3dc3c478fbc172571ef8cca"),
}


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def fetch(name, stop_at):
    """下一个文件；时间到了就停在半路，下次从断的地方接着下。"""
    file_id, size, want = FILES[name]
    out, part = RAW / name, RAW / (name + ".part")
    done = RAW / (name + ".md5ok")
    if out.exists() and out.stat().st_size == size and done.exists():
        return "已有"
    have = part.stat().st_size if part.exists() else 0
    if have < size:
        req = urllib.request.Request(BASE + str(file_id), headers={"Range": f"bytes={have}-"})
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab" if r.status == 206 else "wb") as f:
            while chunk := r.read(1 << 18):
                f.write(chunk)
                if time.time() > stop_at:
                    return None
    got = md5(part)
    if got != want:
        part.unlink()
        sys.exit(f"{name} 的 MD5 对不上：{got}，已删掉，请重下")
    part.replace(out)
    done.write_text(want)
    return "下载好"


def main():
    stop_at = time.time() + (float(sys.argv[1]) if len(sys.argv) > 1 else 1e9)
    RAW.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        state = fetch(name, stop_at)
        if state is None:
            print("时间到，停在", name)
            sys.exit(75)
        print(state, name, flush=True)


if __name__ == "__main__":
    main()

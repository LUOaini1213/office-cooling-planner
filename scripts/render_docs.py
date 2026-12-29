"""把 results/ 里的数写进 README、docs/ 和网页。只读 results/，不用原始数据。

    python scripts/render_docs.py
"""
import _path  # noqa: F401
from cooling.render import outputs


def main():
    for path, text in outputs().items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print("写好", path.name)


if __name__ == "__main__":
    main()

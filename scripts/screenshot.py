"""用本机的 Edge 给网页截图：电脑和手机、浅色和深色各一张，顺便看有没有报错、有没有横着溢出。

    python -m pip install -r requirements-dev.txt
    python scripts/screenshot.py 输出文件夹
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    for name, w, h, scheme in (("desktop-light", 1180, 900, "light"), ("desktop-dark", 1180, 900, "dark"),
                               ("phone-light", 390, 844, "light"), ("phone-dark", 390, 844, "dark")):
        page = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, offline=True).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto((root / "docs/index.html").as_uri())
        wide = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        page.screenshot(path=out / f"{name}.png", full_page=True)
        page.screenshot(path=out / f"{name}-top.png")
        print(name, "报错", errors, "横向溢出", wide)
    b.close()

"""一条命令：下载、核对、重算全部结果、写说明和网页。考题和大模型那两部分不在里面。

    python scripts/run_all.py
"""
import subprocess
import sys

from _path import ROOT

STEPS = [["download.py"], ["build_db.py"], ["make_events.py", "--fresh"], ["compare.py", "rehearsal"], ["compare.py", "seen"],
         ["measure.py", "august"], ["measure.py", "check"], ["trial.py"], ["make_plan.py", "page"], ["render_docs.py"]]

for step in STEPS:
    print("==", *step, flush=True)
    code = subprocess.call([sys.executable, str(ROOT / "scripts" / step[0]), *step[1:]])
    if code:
        sys.exit(code)

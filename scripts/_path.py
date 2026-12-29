"""数据放哪、包从哪找。换位置：设环境变量 COOLING_DATA。"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = Path(os.environ.get("COOLING_DATA") or ROOT / "data")
RAW = DATA / "raw"

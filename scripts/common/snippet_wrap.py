"""Run a docs snippet file unchanged, with httpx traffic logged to logs/<test_id>.jsonl.
Usage: python scripts/common/snippet_wrap.py <test_id> <snippet.py>"""
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.common.client import instrument_httpx  # noqa: E402

test_id, path = sys.argv[1], sys.argv[2]
instrument_httpx(lambda: test_id)
sys.argv = [path]
runpy.run_path(path, run_name="__main__")

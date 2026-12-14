"""Measure catalog loading and subprocess count using the supplied real core."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apps.desktop.contest_package import load_contest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core', type=Path, default=ROOT / 'target/release' /
                        ('magide-core.exe' if sys.platform == 'win32' else 'magide-core'))
    parser.add_argument('--contest', type=Path, default=ROOT / 'examples/contests/mag-bs/MAG_BS.mgc')
    args = parser.parse_args()
    results = []
    for label in ('first_open', 'reopen'):
        started = time.perf_counter()
        with patch('subprocess.Popen', wraps=subprocess.Popen) as processes:
            contest = load_contest(args.contest, args.core)
        results.append(dict(operation=label, seconds=round(time.perf_counter()-started, 3),
                            problems=len(contest.problems), subprocesses=processes.call_count))
    print(json.dumps(dict(platform=sys.platform, core=str(args.core), results=results), indent=2))


if __name__ == '__main__':
    main()

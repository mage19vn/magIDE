"""Build a portable .mgc contest from independent MGJ/JSON problem packages."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apps.desktop.contest_package import ContestPackage, encode_contest, read_problem
from apps.desktop.problem_ui import atomic_write


def build_mgc(title, sources, output, core, description="", duration=0):
    entries = [read_problem(path, core) for path in sources]
    data = encode_contest(ContestPackage(title, description, duration, entries), core)
    atomic_write(output, data)
    return dict(problems=len(entries), before=sum(len(entry.package) for entry in entries), after=len(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", required=True)
    parser.add_argument("--description", default="")
    parser.add_argument("--duration", type=int, default=0)
    parser.add_argument("--problem", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--core", type=Path, default=ROOT / "target/debug/magide-core.exe")
    args = parser.parse_args()
    try:
        print(build_mgc(args.title, args.problem, args.output, args.core, args.description, args.duration))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")

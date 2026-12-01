"""Generator folder: creates complete input/output pairs in the supplied cwd."""
from pathlib import Path
import random
import sys

rng = random.Random(int(sys.argv[1]))
cases = [[0], [-100] * 20, [100] * 20]
cases += [[rng.randint(-100, 100) for _ in range(rng.randint(1, 20))] for _ in range(7)]
for index, values in enumerate(cases, 1):
    Path(f"{index:03}.in").write_text(f"{len(values)}\n" + " ".join(map(str, values)) + "\n", encoding="utf-8")
    Path(f"{index:03}.out").write_text(f"{sum(values)}\n", encoding="utf-8")

"""Generator stdout: argv[1] = seed, argv[2] = 1-based test index."""
import random
import sys

seed, index = map(int, sys.argv[1:3])
rng = random.Random(seed + index * 1_000_003)
n = rng.randint(1, 20)
print(n)
print(*(rng.randint(-100, 100) for _ in range(n)))

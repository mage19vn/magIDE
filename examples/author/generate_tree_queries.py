"""Standalone stdout generator for TREE_PATHS. argv: seed, one-based input index."""
import random
import sys

seed, index = map(int, sys.argv[1:3])
rng = random.Random(seed + index * 1000003)
cases = rng.randint(1, 3)
remaining_n, remaining_q = 80, 100
print(cases)
for case in range(cases):
    reserve = cases - case - 1
    n = rng.randint(1, min(40, remaining_n - reserve))
    q = rng.randint(1, min(60, remaining_q - reserve))
    remaining_n -= n
    remaining_q -= q
    print(n, q)
    edges = [(rng.randint(1, v-1), v) for v in range(2, n+1)]
    rng.shuffle(edges)
    for u, v in edges:
        print(u, v)
    for _ in range(q):
        print(rng.randint(1, n), rng.randint(1, n))

"""Validator for TREE_PATHS: T<=3, n<=40, q<=60, sum(n)<=80, sum(q)<=100."""
import sys

try:
    tokens = iter(map(int, sys.stdin.buffer.read().split()))
    def read():
        return next(tokens)
    cases = read()
    assert 1 <= cases <= 3, "T must be in 1..3"
    total_n = total_q = 0
    for case in range(cases):
        n, q = read(), read()
        assert 1 <= n <= 40 and 1 <= q <= 60, f"case {case+1}: invalid n/q"
        total_n += n
        total_q += q
        parent = list(range(n+1))
        def root(v):
            while parent[v] != v:
                parent[v] = parent[parent[v]]
                v = parent[v]
            return v
        seen = set()
        for _ in range(n-1):
            u, v = read(), read()
            assert 1 <= u <= n and 1 <= v <= n and u != v, "invalid endpoints"
            edge = min(u,v), max(u,v)
            assert edge not in seen, "duplicate edge"
            seen.add(edge)
            a, b = root(u), root(v)
            assert a != b, "cycle in tree"
            parent[a] = b
        assert len({root(v) for v in range(1,n+1)}) == 1, "disconnected tree"
        for _ in range(q):
            u, v = read(), read()
            assert 1 <= u <= n and 1 <= v <= n, "query endpoint out of bounds"
    assert total_n <= 80, "sum(n) exceeds 80"
    assert total_q <= 100, "sum(q) exceeds 100"
    assert next(tokens, None) is None, "extra tokens"
except (AssertionError, StopIteration, ValueError) as error:
    print("Invalid tree-query input:", error, file=sys.stderr)
    sys.exit(1)

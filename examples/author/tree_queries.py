"""Distances on a tree, multiple cases: T; for each case n q, n-1 edges, q pairs."""
import sys

data = iter(map(int, sys.stdin.buffer.read().split()))
answers = []
for _ in range(next(data)):
    n, q = next(data), next(data)
    graph = [[] for _ in range(n)]
    for _ in range(n - 1):
        u, v = next(data) - 1, next(data) - 1
        graph[u].append(v)
        graph[v].append(u)
    depth = [-1] * n
    depth[0] = 0
    parent = [0] * n
    queue = [0]
    for u in queue:
        for v in graph[u]:
            if depth[v] < 0:
                depth[v] = depth[u] + 1
                parent[v] = u
                queue.append(v)
    up = [parent]
    for _ in range(1, n.bit_length()):
        previous = up[-1]
        up.append([previous[previous[v]] for v in range(n)])
    for _ in range(q):
        u, v = next(data) - 1, next(data) - 1
        initial = depth[u] + depth[v]
        if depth[u] < depth[v]:
            u, v = v, u
        delta = depth[u] - depth[v]
        for bit in range(len(up)):
            if delta >> bit & 1:
                u = up[bit][u]
        if u != v:
            for bit in reversed(range(len(up))):
                if up[bit][u] != up[bit][v]:
                    u, v = up[bit][u], up[bit][v]
            u = parent[u]
        answers.append(str(initial - 2 * depth[u]))
print("\n".join(answers))

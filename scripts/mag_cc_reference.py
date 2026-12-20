"""Independent Python answers for MAG_CC, including brute checks on small inputs."""
from bisect import bisect_left, bisect_right, insort
from collections import Counter
from itertools import accumulate, combinations


def union(intervals):
    end = -10**18
    length = 0
    for l, r in sorted(intervals):
        length += max(0, r - max(l, end))
        end = max(end, r)
    return length


def answers(kind, data):
    inp = iter(map(int, data.split()))
    n = next(inp)
    param = next(inp) if kind in (5, 9, 10, 11, 12, 17, 23) else None
    if kind == 24:
        rect = [tuple(next(inp) for _ in range(4)) for _ in range(n)]
        xs = sorted({x for l, b, r, t in rect for x in (l, r)})
        return [sum((z - x) * union((b, t) for l, b, r, t in rect if l <= x < r)
                    for x, z in zip(xs, xs[1:]))]
    if kind in (6, 12, 14, 15, 16, 17, 20, 21, 25):
        rows = [(next(inp), next(inp)) for _ in range(n)]
        a, b = zip(*rows)
    else:
        a = [next(inp) for _ in range(n)]
    keys = sorted(set(a))
    rank = {x: i for i, x in enumerate(keys, 1)}
    if kind == 1:
        return [rank[x] for x in a]
    if kind == 2:
        return [len(keys) + 1 - rank[x] for x in a]
    if kind == 3:
        order = sorted(range(n), key=a.__getitem__)
        seats = dict(zip(order, range(1, n + 1)))
        return [seats[i] for i in range(n)]
    if kind == 4:
        return [len(keys)] + [f'{x} {f}' for x, f in sorted(Counter(a).items())]
    if kind == 5:
        return [keys[k-1] if k <= len(keys) else -1 for k in inp]
    if kind == 6:
        ranks = {x: i for i, x in enumerate(sorted(set(b)), 1)}
        return [f'{rank[x]} {ranks[y]}' for x, y in rows]
    if kind == 7:
        last, out = {}, []
        for i, x in enumerate(a, 1):
            out.append(last.get(x, 0))
            last[x] = i
        return out
    if kind in (8, 9):
        freq = Counter()
        left = best = count = 0
        for i, x in enumerate(a):
            freq[x] += 1
            while (freq[x] > 1 if kind == 8 else len(freq) > param):
                y = a[left]
                freq[y] -= 1
                if not freq[y]:
                    del freq[y]
                left += 1
            count += i - left + 1
            best = max(best, i - left + 1)
        return [best if kind == 8 else count]
    if kind == 10:
        f = Counter(a)
        return [sum(c * (f[param-x] - (2*x == param)) for x, c in f.items()) // 2]
    if kind in (11, 12):
        if kind == 12:
            times, weights = zip(*sorted(rows))
            pref = list(accumulate(weights, initial=0))
        else:
            times, pref = keys, range(len(keys)+1)
        return [pref[bisect_right(times, r)] - pref[bisect_left(times, l)] for l, r in zip(inp, inp)]
    if kind == 13:
        b = list(inp)
        other = {x: i for i, x in enumerate(sorted(set(b)), 1)}
        return [next((i for i, (x, y) in enumerate(zip(a, b), 1) if rank[x] != other[y]), 0)]
    if kind == 14:
        if n < 100:
            return [sum(x == u or y == v for (x, y), (u, v) in combinations(rows, 2))]
        def pairs(values):
            return sum(f*(f-1)//2 for f in Counter(values).values())
        return [pairs(a) + pairs(b) - pairs(rows)]
    if kind == 16:
        return [union(rows)]
    if kind == 25 and n < 100:
        lengths = [union(rows[:i] + rows[i+1:]) for i in range(n)]
        return [lengths.index(max(lengths)) + 1, max(lengths)]
    if kind in (15, 17, 25):
        events = []
        for i, (l, r) in enumerate(rows):
            events.extend([(l, 1, i), (r + (kind == 17), -1, i)])
        active, lost = set(), [0]*n
        best = when = total = exact = 0
        prev = min(a)
        for t, change, i in sorted(events):
            if t > prev and active:
                total += t - prev
                if len(active) > best:
                    best, when = len(active), prev
                if len(active) == param:
                    exact += t - prev
                if len(active) == 1:
                    lost[next(iter(active))] += t - prev
            (active.add if change > 0 else active.remove)(i)
            prev = t
        if kind == 15:
            return [best, when]
        if kind == 17:
            return [exact]
        return [lost.index(min(lost))+1, total-min(lost)]
    if kind == 18:
        return [sum(v*(v-1)//2 for v in Counter(accumulate(a, initial=0)).values())]
    if kind in (19, 22):
        seen, left = [], []
        for x in a:
            left.append(len(seen) - bisect_right(seen, x))
            insort(seen, x)
        if kind == 19:
            return [sum(left)]
        seen.clear()
        ans = 0
        for x, bigger in zip(reversed(a), reversed(left)):
            ans += bigger * bisect_left(seen, x)
            insort(seen, x)
        return [ans]
    if kind == 20:
        cost = sum((x-keys[0])*w for x, w in rows)
        best = cost, keys[0]
        slope, last = -sum(b), keys[0]
        for x, w in sorted(rows):
            cost += (x-last)*slope
            best = min(best, (cost, x))
            slope += 2*w
            last = x
        return best[::-1]
    if kind == 21:
        bids, out = [], []
        for c, x in rows:
            if c == 1:
                insort(bids, x)
            else:
                out.append(1 + len(bids) - bisect_right(bids, x))
        return out
    if kind == 23:
        queries = list(zip(inp, inp))
        if len(keys) in (1, n):
            return [min(len(keys), r-l+1) for l, r in queries]
        return [len(set(a[l-1:r])) for l, r in queries]
    raise ValueError(kind)


def solve(kind, data):
    sep = ' ' if kind in (1, 2, 3, 7, 15, 20, 25) else '\n'
    return sep.join(map(str, answers(kind, data))) + '\n'

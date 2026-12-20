"""Build and cross-check the MAG_CC offline contest."""
import argparse
import random
from pathlib import Path

from build_mag_bs import ROOT, build_collection
from mag_bs_cases import batch, line_case, vector_case
from mag_cc_reference import solve
from mag_cc_solutions import cpp_source

LIMIT = 10**9
POSITIVE = {4, 5, 7, 8, 9, 21, 23}


def make_case(kind, n, rng, mode):
    lo = 1 if kind in POSITIVE else 0 if kind == 2 else -LIMIT
    hi = LIMIT
    pool = [lo, lo + 1, 4, 8, 10, hi - 1, hi]
    if lo < 0:
        pool += [-8, -4, 0]
    if mode == 'single':
        a = [hi]
    elif mode == 'ties':
        a = [0 if lo <= 0 else 4] * n
    elif mode == 'edges':
        a = [lo, hi, lo, lo + 1, hi - 1, hi]
    elif mode == 'descending':
        a = [hi - i*19997 for i in range(n)]
    elif mode == 'mixed':
        a = [lo + (i * 7919 % 503) * 1777 for i in range(n)]
    elif mode == 'sparse':
        a = [rng.randint(lo, hi) for _ in range(n)]
    else:
        a = rng.choices(pool, k=n)
    assert len(a) == n and lo <= min(a) <= max(a) <= hi
    large = n >= 1000
    q = n if large else rng.randint(2, 9)
    k = n if mode == 'ties' else 1 if mode == 'single' else rng.randint(1, min(n, 20))
    if kind == 5:
        return line_case(a, [rng.choice([1, hi, n, len(set(a))+1]) for _ in range(q)] if not large
                         else [1 + i % (n+1) for i in range(q)])
    if kind in (11, 12, 23):
        if kind == 23:
            def endpoint():
                return rng.randint(1, n)
        else:
            def endpoint():
                return rng.choice(a) if rng.randrange(2) else rng.randint(lo, hi)
        queries = [tuple(sorted((endpoint(), endpoint()))) for _ in range(q)]
        queries[0] = (1, n) if kind == 23 else (lo, hi)
        if kind == 12:
            rows = [(x, hi if mode == 'ties' else rng.choice(pool)) for x in a]
            return f'{n} {q}\n' + batch(rows + queries).split('\n', 1)[1]
        return line_case(a, queries)
    if kind in (6, 14):
        b = a[::-1] if mode in ('ties', 'edges', 'descending') else rng.choices(pool, k=n)
        return batch(list(zip(a, b)))
    if kind in (9, 10):
        return vector_case(a, k if kind == 9 else rng.choice([0, 0, lo, hi, 4, -4]))
    if kind == 13:
        b = a if mode in ('ties', 'single') else rng.choices(pool, k=n)
        if mode == 'descending':
            b = list(range(n, 0, -1))
        if mode == 'mixed':
            b = a[:-1] + [a[0]]
        return f'{n}\n' + ' '.join(map(str, a)) + '\n' + ' '.join(map(str, b)) + '\n'
    if kind in (15, 16, 17, 25):
        if mode == 'edges':
            rows = [(lo, -1), (-1, 1), (1, hi), (-1, 1), (7, 8), (6, 7)]
        elif mode == 'ties':
            rows = [(lo, hi)] * n
        elif mode == 'descending':
            rows = [(x-19997, x) for x in a]
        elif kind == 17 and mode == 'single':
            rows = [(hi, hi)]
        else:
            rows = []
            for x in a:
                l, r = sorted((x, rng.choice(pool)))
                if l == r and kind != 17:
                    l, r = (l-1, r) if l > lo else (l, r+1)
                rows.append((l, r))
        if kind == 17:
            return f'{n} {k}\n' + batch(rows).split('\n', 1)[1]
        return batch(rows)
    if kind == 20:
        if mode == 'ties':
            return batch([(lo, 10000), (hi, 10000)] * (n//2))
        return batch([(x, rng.randint(1, 10000)) for x in a])
    if kind == 21:
        rows = [(rng.choice([1, 1, 2]), x) for x in a]
        rows[-1] = (2, a[-1])
        return batch(rows)
    if kind == 24:
        if mode == 'single':
            return batch([(lo, lo, hi, hi)])
        if mode == 'ties':
            return batch([(-1, -1, 1, 1)] * n)
        if mode == 'descending':
            return batch([(lo+i, lo+2*i, hi-i, hi-2*i) for i in range(n)])
        rows = []
        for _ in a:
            values = pool if mode != 'sparse' else range(lo, hi+1)
            l, r = sorted(rng.sample(values, 2))
            b, t = sorted(rng.sample(values, 2))
            rows.append((l, b, r, t))
        return batch(rows)
    return f'{n}\n' + ' '.join(map(str, a)) + '\n'


def cases_for(problem):
    kind = problem['number']
    rng = random.Random(20261220 + kind)
    maximum = {5: 25000, 11: 25000, 12: 20000, 23: 25000, 24: 500}.get(kind, 40000)
    yield 'original_sample', problem['sample_input']
    yield 'single', make_case(kind, 1, rng, 'single')
    yield 'edges', make_case(kind, 6, rng, 'edges')
    yield 'ties', make_case(kind, 8, rng, 'ties')
    for i in range(18):
        yield f'random_{i:02}', make_case(kind, 3 + 2*i, rng, 'sparse' if i % 4 == 0 else 'random')
    yield 'descending', make_case(kind, maximum, rng, 'descending')
    yield 'mixed', make_case(kind, 1500 if kind != 24 else 250, rng, 'mixed')
    yield 'large', make_case(kind, maximum if kind in (18, 20, 24) else min(5000, maximum),
                             rng, 'sparse' if kind == 24 else 'ties')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core', type=Path, default=ROOT/'target/debug/magide-core.exe')
    parser.add_argument('--cpp')
    args = parser.parse_args()
    build_collection(args.core, args.cpp, 'mag-cc', 'MAG_CC',
                     'Mây và đoạn băng bị cắt · Nén tọa độ',
                     'Nén tọa độ, nơi cả tỷ cây số thu vừa một trang giấy. Mây nén được cả Đồi Cỏ, còn Bò vẫn chưa nén nổi một tiếng thở dài.',
                     cpp_source, cases_for, solve)

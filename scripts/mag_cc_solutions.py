"""C++17 teacher solutions for MAG_CC."""
from textwrap import indent

HEADER = """#include <bits/stdc++.h>
using namespace std;
using ll = long long;
"""

RANKS = """
template<class T>
vector<T> distinctKeys(vector<T> v) {
    sort(v.begin(), v.end());
    v.erase(unique(v.begin(), v.end()), v.end());
    return v;
}

template<class T>
int pos(const vector<T>& keys, T value) {
    return lower_bound(keys.begin(), keys.end(), value) - keys.begin();
}
"""

BIT = """
struct Fenwick {
    vector<int> tree;
    Fenwick(int n) : tree(n + 1) {}
    void add(int i, int v) {
        for (; i < (int)tree.size(); i += i & -i) tree[i] += v;
    }
    int sum(int i) {
        int s = 0;
        for (; i > 0; i -= i & -i) s += tree[i];
        return s;
    }
};
"""

BODY = {
1: """for (ll x : a) cout << pos(keys, x) + 1 << ' ';""",
2: """for (ll x : a) cout << keys.size() - pos(keys, x) << ' ';""",
3: """vector<pair<ll, int>> order;
for (int i = 0; i < n; ++i) order.push_back({a[i], i});
sort(order.begin(), order.end());
vector<int> seat(n);
for (int i = 0; i < n; ++i) seat[order[i].second] = i + 1;
for (int x : seat) cout << x << ' ';""",
4: r"""vector<int> count(keys.size());
for (ll x : a) ++count[pos(keys, x)];
cout << keys.size() << '\n';
for (int i = 0; i < (int)keys.size(); ++i)
    cout << keys[i] << ' ' << count[i] << '\n';""",
5: r"""while (q--) {
    int k;
    cin >> k;
    cout << (k <= (int)keys.size() ? keys[k - 1] : -1) << '\n';
}""",
6: r"""auto X = distinctKeys(x), Y = distinctKeys(y);
for (int i = 0; i < n; ++i)
    cout << pos(X, x[i]) + 1 << ' ' << pos(Y, y[i]) + 1 << '\n';""",
7: """vector<int> last(keys.size());
for (int i = 0; i < n; ++i) {
    int r = pos(keys, a[i]);
    cout << last[r] << ' ';
    last[r] = i + 1;
}""",
8: """vector<int> last(keys.size(), -1);
int left = 0, best = 0;
for (int i = 0; i < n; ++i) {
    int r = pos(keys, a[i]);
    left = max(left, last[r] + 1);
    last[r] = i;
    best = max(best, i - left + 1);
}
cout << best;""",
9: """vector<int> freq(keys.size());
int left = 0, kinds = 0;
ll ans = 0;
for (int i = 0; i < n; ++i) {
    if (++freq[pos(keys, a[i])] == 1) ++kinds;
    while (kinds > k) {
        if (--freq[pos(keys, a[left++])] == 0) --kinds;
    }
    ans += i - left + 1;
}
cout << ans;""",
10: """vector<int> freq(keys.size());
ll ans = 0;
for (ll x : a) {
    int r = pos(keys, s - x);
    if (r < (int)keys.size() && keys[r] == s - x) ans += freq[r];
    ++freq[pos(keys, x)];
}
cout << ans;""",
11: r"""while (q--) {
    ll l, r;
    cin >> l >> r;
    auto first = lower_bound(keys.begin(), keys.end(), l);
    auto after = upper_bound(keys.begin(), keys.end(), r);
    cout << after - first << '\n';
}""",
12: r"""auto keys = distinctKeys(x);
vector<ll> pref(keys.size() + 1);
for (int i = 0; i < n; ++i) pref[pos(keys, x[i]) + 1] += y[i];
for (int i = 1; i < (int)pref.size(); ++i) pref[i] += pref[i - 1];
while (q--) {
    ll l, r;
    cin >> l >> r;
    int end = upper_bound(keys.begin(), keys.end(), r) - keys.begin();
    cout << pref[end] - pref[pos(keys, l)] << '\n';
}""",
13: """vector<ll> b(n);
for (ll &x : b) cin >> x;
auto other = distinctKeys(b);
for (int i = 0; i < n; ++i) {
    if (pos(keys, a[i]) != pos(other, b[i])) {
        cout << i + 1;
        return 0;
    }
}
cout << 0;""",
14: """auto pairs = [](auto v) {
    auto keys = distinctKeys(v);
    vector<int> freq(keys.size());
    ll ans = 0;
    for (auto p : v) ans += freq[pos(keys, p)]++;
    return ans;
};
vector<pair<ll, ll>> points;
for (int i = 0; i < n; ++i) points.push_back({x[i], y[i]});
cout << pairs(x) + pairs(y) - pairs(points);""",
15: """int active = 0, best = 0;
ll when = 0;
for (int i = 0; i < (int)keys.size(); ++i) {
    active += diff[i];
    if (active > best) {
        best = active;
        when = keys[i];
    }
}
cout << best << ' ' << when;""",
16: """int active = 0;
ll length = 0;
for (int i = 0; i + 1 < (int)keys.size(); ++i) {
    active += diff[i];
    if (active > 0) length += keys[i + 1] - keys[i];
}
cout << length;""",
18: """vector<ll> pref(n + 1);
for (int i = 0; i < n; ++i) pref[i + 1] = pref[i] + a[i];
auto keys = distinctKeys(pref);
vector<int> freq(keys.size());
ll ans = 0;
for (ll p : pref) ans += freq[pos(keys, p)]++;
cout << ans;""",
19: """Fenwick bit(keys.size());
ll ans = 0;
for (int i = 0; i < n; ++i) {
    int r = pos(keys, a[i]) + 1;
    ans += i - bit.sum(r);
    bit.add(r, 1);
}
cout << ans;""",
20: """auto keys = distinctKeys(x);
vector<ll> weight(keys.size());
ll total = 0;
for (int i = 0; i < n; ++i) {
    weight[pos(keys, x[i])] += y[i];
    total += y[i];
}
ll prefix = 0, p = 0, cost = 0;
for (int i = 0; i < (int)keys.size(); ++i) {
    prefix += weight[i];
    if (2 * prefix >= total) {
        p = keys[i];
        break;
    }
}
for (int i = 0; i < n; ++i) cost += y[i] * abs(x[i] - p);
cout << p << ' ' << cost;""",
21: r"""auto prices = distinctKeys(y);
Fenwick bit(prices.size());
int bids = 0;
for (int i = 0; i < n; ++i) {
    int r = pos(prices, y[i]) + 1;
    if (x[i] == 1) {
        bit.add(r, 1);
        ++bids;
    } else {
        cout << 1 + bids - bit.sum(r) << '\n';
    }
}""",
22: """Fenwick left(keys.size()), right(keys.size());
vector<int> greaterLeft(n);
for (int i = 0; i < n; ++i) {
    int r = pos(keys, a[i]) + 1;
    greaterLeft[i] = i - left.sum(r);
    left.add(r, 1);
}
ll ans = 0;
for (int i = n - 1; i >= 0; --i) {
    int r = pos(keys, a[i]) + 1;
    ans += 1LL * greaterLeft[i] * right.sum(r - 1);
    right.add(r, 1);
}
cout << ans;""",
23: r"""vector<vector<pair<int, int>>> ending(n + 1);
for (int j = 0; j < q; ++j) {
    int l, r;
    cin >> l >> r;
    ending[r].push_back({l, j});
}
Fenwick bit(n);
vector<int> last(keys.size()), ans(q);
for (int i = 1; i <= n; ++i) {
    int v = pos(keys, a[i - 1]);
    if (last[v]) bit.add(last[v], -1);
    last[v] = i;
    bit.add(i, 1);
    for (auto [l, j] : ending[i]) ans[j] = bit.sum(i) - bit.sum(l - 1);
}
for (int x : ans) cout << x << '\n';""",
24: """vector<array<ll, 4>> rect(n);
vector<ll> X, Y;
for (auto &[l, b, r, t] : rect) {
    cin >> l >> b >> r >> t;
    X.push_back(l); X.push_back(r);
    Y.push_back(b); Y.push_back(t);
}
X = distinctKeys(X);
Y = distinctKeys(Y);
vector<vector<int>> d(X.size(), vector<int>(Y.size()));
for (auto [l, b, r, t] : rect) {
    int i = pos(X, l), j = pos(X, r), u = pos(Y, b), v = pos(Y, t);
    ++d[i][u]; --d[j][u]; --d[i][v]; ++d[j][v];
}
ll area = 0;
for (int i = 0; i + 1 < (int)X.size(); ++i) {
    for (int j = 0; j + 1 < (int)Y.size(); ++j) {
        if (i) d[i][j] += d[i - 1][j];
        if (j) d[i][j] += d[i][j - 1];
        if (i && j) d[i][j] -= d[i - 1][j - 1];
        if (d[i][j] > 0) area += (X[i + 1] - X[i]) * (Y[j + 1] - Y[j]);
    }
}
cout << area;""",
25: """vector<ll> owner(keys.size()), lost(n);
for (int i = 0; i < n; ++i) {
    owner[pos(keys, x[i])] += i;
    owner[pos(keys, y[i])] -= i;
}
ll total = 0, id = 0;
int active = 0;
for (int i = 0; i + 1 < (int)keys.size(); ++i) {
    active += diff[i];
    id += owner[i];
    ll width = keys[i + 1] - keys[i];
    if (active > 0) total += width;
    if (active == 1) lost[id] += width;
}
int best = min_element(lost.begin(), lost.end()) - lost.begin();
cout << best + 1 << ' ' << total - lost[best];"""
}
BODY[17] = BODY[16].replace('active > 0', 'active == k')


def cpp_source(kind):
    code = HEADER
    if kind != 3:
        code += RANKS
    if kind in (19, 21, 22, 23):
        code += BIT
    main = """ios::sync_with_stdio(false);
cin.tie(nullptr);
int n;
cin >> n;
"""
    if kind in (5, 11, 12, 23):
        main += "int q;\ncin >> q;\n"
    if kind in (9, 17):
        main += "int k;\ncin >> k;\n"
    if kind == 10:
        main += "ll s;\ncin >> s;\n"
    if kind in (6, 12, 14, 15, 16, 17, 20, 21, 25):
        main += """vector<ll> x(n), y(n);
for (int i = 0; i < n; ++i) cin >> x[i] >> y[i];
"""
        if kind == 17:
            main += "for (ll &r : y) ++r;\n"
        if kind in (15, 16, 17, 25):
            main += """vector<ll> keys = x;
keys.insert(keys.end(), y.begin(), y.end());
keys = distinctKeys(keys);
vector<int> diff(keys.size());
for (int i = 0; i < n; ++i) {
    ++diff[pos(keys, x[i])];
    --diff[pos(keys, y[i])];
}
"""
    elif kind != 24:
        main += "vector<ll> a(n);\nfor (ll &x : a) cin >> x;\n"
        if kind not in (3, 18):
            main += "auto keys = distinctKeys(a);\n"
    return code + "\nint main() {\n" + indent(main + BODY[kind], "    ") + "\n}\n"

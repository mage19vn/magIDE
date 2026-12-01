#include <algorithm>
#include <iostream>
#include <vector>
using namespace std;
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int tests;
    if (!(cin >> tests)) return 1;
    while (tests--) {
        int n, q;
        cin >> n >> q;
        vector<vector<int>> graph(n);
        for (int i = 1, u, v; i < n; ++i) {
            cin >> u >> v;
            graph[--u].push_back(--v);
            graph[v].push_back(u);
        }
        vector<int> depth(n, -1), parent(n), queue(1, 0);
        depth[0] = 0;
        for (size_t i = 0; i < queue.size(); ++i) {
            int u = queue[i];
            for (int v : graph[u]) if (depth[v] < 0) {
                depth[v] = depth[u] + 1;
                parent[v] = u;
                queue.push_back(v);
            }
        }
        int levels = 1;
        while ((1LL << levels) <= n) ++levels;
        vector<vector<int>> up(levels, parent);
        for (int bit = 1; bit < levels; ++bit)
            for (int v = 0; v < n; ++v) up[bit][v] = up[bit-1][up[bit-1][v]];
        while (q--) {
            int u, v;
            cin >> u >> v;
            --u; --v;
            int initial = depth[u] + depth[v];
            if (depth[u] < depth[v]) swap(u, v);
            int delta = depth[u] - depth[v];
            for (int bit = 0; bit < levels; ++bit) if (delta >> bit & 1) u = up[bit][u];
            if (u != v) {
                for (int bit = levels - 1; bit >= 0; --bit) if (up[bit][u] != up[bit][v]) {
                    u = up[bit][u]; v = up[bit][v];
                }
                u = parent[u];
            }
            cout << initial - 2 * depth[u] << '\n';
        }
    }
}

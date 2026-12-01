#include <iostream>
#include <vector>
int main() {
    std::ios::sync_with_stdio(false); std::cin.tie(nullptr);
    int n; if (!(std::cin >> n)) return 0;
    std::vector<int> bit(n + 1);
    long long answer = 0;
    for (int seen = 0; seen < n; ++seen) {
        int value; std::cin >> value;
        int prefix = 0;
        for (int i = value + 1; i > 0; i -= i & -i) prefix += bit[i];
        answer += seen - prefix;
        for (int i = value + 1; i <= n; i += i & -i) ++bit[i];
    }
    std::cout << answer << '\n';
}

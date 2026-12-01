// stdout generator: argv[1] = seed, argv[2] = 1-based case index.
#include <iostream>
#include <random>
#include <string>
int main(int argc, char** argv) {
    if (argc != 3) return 1;
    const auto seed = std::stoull(argv[1]);
    const auto index = std::stoull(argv[2]);
    std::mt19937_64 rng(seed ^ (index * 1000003ULL));
    const int n = 1 + rng() % 20;
    std::cout << n << '\n';
    for (int i = 0; i < n; ++i) {
        if (i) std::cout << ' ';
        std::cout << static_cast<int>(rng() % 201) - 100;
    }
    std::cout << '\n';
}

// Reference implementation of the MGJ run payload, without the Rust container header.
// Production container/length/checksum and JSON integration: crates/core-cli/src/mgj.rs.
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
constexpr std::size_t LIMIT = 16 * 1024 * 1024;
void encode(std::istream& input, std::ostream& output) {
    std::size_t count = 0, bytes = 0;
    unsigned previous = 0;
    char c;
    auto flush = [&] { output << count << 'x' << (previous ? '\t' : ' ') << '\n'; };
    while (input.get(c)) {
        if (++bytes > LIMIT) throw std::runtime_error("Input exceeds 16 MiB");
        auto byte = static_cast<unsigned char>(c);
        for (int shift = 7; shift >= 0; --shift) {
            unsigned bit = (byte >> shift) & 1u;
            if (count && bit != previous) { flush(); count = 0; }
            previous = bit;
            ++count;
        }
    }
    if (count) flush();
}
void decode(std::istream& input, std::ostream& output) {
    std::size_t total = 0;
    unsigned byte = 0, filled = 0;
    int previous = -1;
    std::string line;
    while (std::getline(input, line)) {
        if (input.eof() || line.size() < 3 || line.size() > 13 || line[line.size()-2] != 'x')
            throw std::runtime_error("Invalid or truncated run");
        char symbol = line.back();
        if (symbol != ' ' && symbol != '\t') throw std::runtime_error("Expected space/tab bit");
        unsigned bit = symbol == '\t';
        if (previous == static_cast<int>(bit)) throw std::runtime_error("Runs must alternate");
        previous = bit;
        std::size_t count = 0;
        for (std::size_t i = 0; i + 2 < line.size(); ++i) {
            if (line[i] < '0' || line[i] > '9' || (i == 0 && line[i] == '0'))
                throw std::runtime_error("Invalid count");
            unsigned digit = line[i] - '0';
            if (count > (LIMIT * 8 - digit) / 10) throw std::runtime_error("Count exceeds limit");
            count = count * 10 + digit;
        }
        if (!count || count > LIMIT * 8 - total) throw std::runtime_error("Decoded data exceeds limit");
        total += count;
        while (count--) {
            byte = (byte << 1) | bit;
            if (++filled == 8) { output.put(static_cast<char>(byte)); byte = filled = 0; }
        }
    }
    if (filled) throw std::runtime_error("Incomplete byte");
}
int main(int argc, char** argv) {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    try {
        if (argc != 2) throw std::runtime_error("Usage: encode.exe encode|decode < input > output");
        const std::string mode = argv[1];
        if (mode == "encode") encode(std::cin, std::cout);
        else if (mode == "decode") decode(std::cin, std::cout);
        else throw std::runtime_error("Expected encode or decode");
        if (!std::cout) throw std::runtime_error("Output write failed");
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}

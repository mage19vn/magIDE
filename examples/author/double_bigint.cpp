#include <algorithm>
#include <iostream>
#include <string>
int main() {
    std::string number;
    if (!(std::cin >> number)) return 1;
    const bool negative = number[0] == '-';
    if (number[0] == '-' || number[0] == '+') number.erase(0, 1);
    const auto first = number.find_first_not_of('0');
    if (first == std::string::npos) {
        std::cout << "0\n";
        return 0;
    }
    number.erase(0, first);
    int carry = 0;
    std::string result;
    for (auto it = number.rbegin(); it != number.rend(); ++it) {
        const int digit = 2 * (*it - '0') + carry;
        result.push_back(static_cast<char>('0' + digit % 10));
        carry = digit / 10;
    }
    if (carry) result.push_back(static_cast<char>('0' + carry));
    std::reverse(result.begin(), result.end());
    if (negative) std::cout << '-';
    std::cout << result << '\n';
}

"""Build the self-contained offline DZERO27 package from SampleDe.png.

The two independent formulas below verify every generated answer. Inputs are
already embedded in the resulting JSON; the app never needs this generator to judge.
"""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = 1_000_000_007
MAX_N = 10**18
SEED = 2027

CPP_SOLUTION = '''#include <iostream>
using namespace std;

int main() {
\tios::sync_with_stdio(false);
\tcin.tie(nullptr);
\tunsigned long long n, answer = 0;
\tconst unsigned long long MOD = 1000000007ULL;
\tif (!(cin >> n)) return 0;
\twhile (n) {
\t\tn /= 5;
\t\tanswer = (answer + n) % MOD;
\t}
\tcout << answer << '\\n';
\treturn 0;
}
'''

PYTHON_SOLUTION = '''import sys


def solve():
\tn = int(sys.stdin.buffer.readline())
\tanswer = 0
\twhile n:
\t\tn //= 5
\t\tanswer = (answer + n) % 1_000_000_007
\tprint(answer)


if __name__ == "__main__":
\tsolve()
'''

EXPLANATION = '''## Ý tưởng

Mỗi chữ số 0 tận cùng cần một cặp thừa số 2 và 5. Trong N!, thừa số 2 luôn có đủ;
vì vậy chỉ cần đếm số thừa số 5:

```text
z(N!) = floor(N / 5) + floor(N / 25) + floor(N / 125) + ...
```

Chia N cho 5 liên tiếp và cộng thương, lấy dư 1 000 000 007 sau mỗi bước.
Không tính giai thừa và không nhân dồn lũy thừa 5 để tránh tràn số.

**Độ phức tạp:** O(log₅ N) thời gian, O(1) bộ nhớ. C++ dùng số nguyên 64 bit.
'''

STATEMENT = '''# DZERO27 — Giải mã tín hiệu vệ tinh

Vào năm 2027, Chiến dịch Giám sát Không gian số Quốc gia triển khai vệ tinh
**VNASAT-2027** để thu thập dữ liệu định vị quỹ đạo. Để bảo mật đường truyền về
Trung tâm Điều hành Mặt đất, hệ thống nén dữ liệu dưới dạng một khối mã hóa **N!**
(N giai thừa) cực lớn.

Tuy nhiên, nhiễu bức xạ không gian làm suy hao và biến dạng các bit dữ liệu tương ứng
với **các chữ số 0 liên tiếp tính từ cuối** của N!. Hệ thống giải mã cần xác định
chính xác số lượng chữ số 0 bị mất này.

Tham số N có thể lên tới **10¹⁸**. Tính trực tiếp N! sẽ không khả thi. Do giới hạn
thanh ghi giải mã, hãy xuất số chữ số 0 tận cùng của N!, **lấy dư cho 10⁹ + 7**.

## Yêu cầu

Cho số nguyên dương N, tính số lượng chữ số 0 liên tiếp ở cuối N! theo modulo 1 000 000 007.

## Input

Một dòng duy nhất chứa số nguyên dương **N**, với **1 ≤ N ≤ 10¹⁸**.

## Output

In một số nguyên duy nhất là số chữ số 0 tận cùng của N! lấy dư cho **1 000 000 007**.

## Ví dụ 1

Input:

```text
10
```

Output:

```text
2
```

10! = 3 628 800 có hai chữ số 0 tận cùng.

## Ví dụ 2

Input:

```text
25
```

Output:

```text
6
```

## Giới hạn và cách nộp offline

| Mục | Giá trị |
| --- | --- |
| Thời gian | 1 giây / test (wall time, bao gồm khởi động chương trình) |
| Bộ nhớ theo đề gốc | 256 MiB |
| Ngôn ngữ | C++17, Python |
| Kiểm tra output | So sánh token, bỏ qua khác biệt khoảng trắng |

Bản offline nhận **stdin/stdout** hoặc tệp **DZERO27.INP / DZERO27.OUT** như đề gốc.
Nếu chương trình tạo DZERO27.OUT, bộ chấm sử dụng nội dung tệp đó, kể cả khi tệp rỗng.
Bạn có thể viết lời giải trong tab bất kỳ rồi bấm **Nộp offline**.

*Nội dung được chuyển sang Markdown từ ảnh SampleDe.png do người dùng cung cấp.
Ví dụ 25 là ví dụ bổ sung. Giới hạn bộ nhớ hiện là thông tin của đề; M2 chưa chấm MLE.*
'''


def answer(n):
    value = n
    total = 0
    while value:
        value //= 5
        total += value
    return total % MOD


def independent_answer(n):
    value, digit_sum = n, 0
    while value:
        digit_sum += value % 5
        value //= 5
    return ((n - digit_sum) // 4) % MOD


def splitmix64(value):
    mask = (1 << 64) - 1
    value = (value + 0x9E3779B97F4A7C15) & mask
    value = ((value ^ (value >> 30)) * 0xBF58476D1CE4E5B9) & mask
    value = ((value ^ (value >> 27)) * 0x94D049BB133111EB) & mask
    return value ^ (value >> 31)


def build_problem():
    for n in range(1, 201):
        literal = str(math.factorial(n))
        assert answer(n) == len(literal) - len(literal.rstrip("0"))
    cases = [(10, "sample"), (25, "sample"), (1, "sample")]
    cases += [(n, "boundary") for n in [2, 3, 4, 5, 6, 9, 11, 24, 26, MOD - 1, MOD, MOD + 1,
                                         4 * MOD, 5 * MOD, 10**9, 10**12, 10**15, MAX_N - 1, MAX_N]]
    power = 5
    while power <= MAX_N:
        cases += [(n, "power-of-five") for n in (power - 1, power, power + 1) if 1 <= n <= MAX_N]
        power *= 5
    cases += [(splitmix64(SEED + index) % MAX_N + 1, "random") for index in range(24)]
    tests, seen = [], set()
    for n, origin in cases:
        if n in seen:
            continue
        seen.add(n)
        expected = answer(n)
        assert expected == independent_answer(n)
        tests.append(dict(id=f"n-{n}", input=f"{n}\n", answer=f"{expected}\n",
                          visibility="sample" if origin == "sample" else "private",
                          provenance=dict(origin=origin, seed=SEED if origin == "random" else None)))
    return dict(format="magide.problem", schema_version=1, kind="judge", id="DZERO27",
                title="DZERO27 — Giải mã tín hiệu vệ tinh", statement_md=STATEMENT,
                source=dict(image="SampleDe.png", caption="Bài 1 — DTQG Vĩnh Long — Ngày 2 — 2026–2027"),
                languages=["cpp", "python"], limits=dict(wall_ms=1000, memory_mib=256, output_bytes=8 * 1024 * 1024),
                checker=dict(type="tokens", version=1),
                io=dict(mode="auto", input_file="DZERO27.INP", output_file="DZERO27.OUT"),
                solutions=[dict(language="cpp", source=CPP_SOLUTION, explanation_md=EXPLANATION),
                           dict(language="python", source=PYTHON_SOLUTION, explanation_md=EXPLANATION)],
                generator=dict(name="dzero27-boundary-splitmix64", version=1, seed=SEED,
                               random_tests=24, verified_by="quotient-sum and base-5 digit-sum; factorial for N<=200"),
                tests=tests)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "examples/problems/DZERO27.json")
    args = parser.parse_args()
    problem = build_problem()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(problem, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {args.output}: {len(problem['tests'])} verified tests, 2 solutions, seed {SEED}")

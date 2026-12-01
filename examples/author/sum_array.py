import sys

data = list(map(int, sys.stdin.buffer.read().split()))
n = data[0]
assert len(data) == n + 1
print(sum(data[1:]))

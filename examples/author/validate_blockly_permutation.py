import sys
data=list(map(int,sys.stdin.buffer.read().split()))
assert data and 1<=data[0]<=100000, 'n phải trong 1…100000'
n=data[0];a=data[1:]
assert len(a)==n, 'Số phần tử không bằng n'
assert len(set(a))==n and all(0<=x<n for x in a), 'Dãy phải là hoán vị 0…n−1'

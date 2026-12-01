"""Reference: count inversions of a permutation using a Fenwick tree."""
import sys

data=list(map(int,sys.stdin.buffer.read().split()))
n=data[0];tree=[0]*(n+1);answer=0
for seen,value in enumerate(data[1:]):
    index=value+1;prefix=0
    while index>0:
        prefix+=tree[index];index-=index&-index
    answer+=seen-prefix;index=value+1
    while index<=n:
        tree[index]+=1;index+=index&-index
print(answer)

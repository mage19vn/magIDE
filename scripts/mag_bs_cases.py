"""Deterministic boundary, random and stress cases for the 25 MAG_BS packages."""
from decimal import Decimal
import random


def line_case(a,queries):
    return f'{len(a)} {len(queries)}\n'+ ' '.join(map(str,a))+'\n'+'\n'.join(' '.join(map(str,q)) if isinstance(q,tuple) else str(q) for q in queries)+'\n'


def vector_case(a,parameter):
    return f'{len(a)} {parameter}\n'+' '.join(map(str,a))+'\n'


def batch(rows):
    return str(len(rows))+'\n'+'\n'.join(' '.join(map(str,row)) if isinstance(row,tuple) else str(row) for row in rows)+'\n'


def cases_for(problem):
    source=problem['source_number'];rng=random.Random(20270100+source)
    cases=[('original_sample',problem['sample_input'])]
    def add(name,text):
        if text not in (data for _,data in cases):cases.append((name,text))
    if source<=10:
        a=[0] if source==9 else [1]
        query=[(0,0),(1,1),(0,10**9)] if source==7 else [1,2,10**18] if source==10 else [1,2,10**9]
        add('one_item',line_case(a,query))
        a=[1,2,3,4,5] if source in (1,9,10) else [5]*8
        query=[(0,4),(5,5),(6,20)] if source==7 else [1,5,20]
        add('equal_and_edges',line_case(a,query))
        for index in range(18):
            n=rng.randint(1,25);q=rng.randint(1,20)
            a=sorted(rng.sample(range(1,120),n)) if source in (1,9,10) else sorted(rng.randint(1,20) for _ in range(n))
            queries=[tuple(sorted((rng.randint(0,25),rng.randint(0,25)))) if source==7 else rng.randint(1,150 if source==10 else 25) for _ in range(q)]
            add(f'random_{index:02}',line_case(a,queries))
        n=25000;a=list(range(1,n+1)) if source in (1,9,10) else [10**9]*n
        queries=[(0,0),(1,10**9),(10**9,10**9)] if source==7 else [1,n//2,n,10**9]
        add('long_array',line_case(a,queries))
        query=(1,1) if source==7 else 1
        add('max_queries',line_case([1],[query]*200000))
        if source==10:add('large_64bit',line_case([1,2,10**18],[1,10**18-1,10**18]))
    elif source in (11,21,22):
        add('zero_one_and_max',batch([0,1,2,3,4,8,9,10,15,16,17,10**18]))
        formula={11:lambda n:n*n,21:lambda n:n*(n+1)//2,22:lambda n:2*n*(n+1)}[source]
        add('just_before_after',batch([value for n in (2,3,10,1000,99999999) for value in (formula(n)-1,formula(n),formula(n)+1)]))
        for index in range(18):add(f'random_{index:02}',batch([rng.randrange(10**18+1) for _ in range(rng.randint(1,12))]))
        add('max_queries',batch([10**18]*10000))
    elif source in (12,13,14,15,16):
        if source==12:
            add('minimum',vector_case([1],1));add('large_64bit',vector_case([10**9],10**9));add('simultaneous',vector_case([3]*5,11))
        elif source==13:
            add('impossible',vector_case([1],2));add('whole_rope',vector_case([10**9],1));add('unit_length',vector_case([10**9],10**9))
        elif source==14:
            add('two_ends',vector_case([0,10**9],2));add('all_posts',vector_case([3,1,8],3))
        elif source==15:
            add('one_package',vector_case([10**9],1));add('one_day',vector_case([3,1,4,1,5],1));add('one_per_day',vector_case([3,1,4,1,5],5))
        else:
            add('minimum_speed',vector_case([10**9],10**12));add('one_per_hour',vector_case([5,1,9],3))
        for index in range(18):
            n=rng.randint(2,9) if source==14 else rng.randint(1,15)
            a=rng.sample(range(0,100),n) if source==14 else [rng.randint(1,100) for _ in range(n)]
            parameter={12:lambda:rng.randint(1,200),13:lambda:rng.randint(1,sum(a)+20),14:lambda:rng.randint(2,n),15:lambda:rng.randint(1,n),16:lambda:rng.randint(n,max(n,sum(a)+20))}[source]()
            add(f'random_{index:02}',vector_case(a,parameter))
        n=200000 if source==12 else 25000
        a=list(range(n-1,-1,-1)) if source==14 else [1 if source==12 else 10**9]*n
        parameter={12:10**9,13:10**9,14:n,15:1,16:10**12}[source]
        add('stress_and_overflow',vector_case(a,parameter))
    elif source in (17,19):
        add('zero_and_extremes',batch(['0','0.000001','0.01','2','3','10','1000000000000','999999999999.999999']))
        add('single',batch(['2.250000' if source==17 else '3.000000']))
        for index in range(16):
            add(f'random_{index:02}',batch([format(Decimal(rng.randrange(10**18+1))/1000000,'f') for _ in range(rng.randint(1,9))]))
        add('max_queries',batch(['0','0.000001','3','1000000000000']*250))
    elif source==18:
        add('tiny_answer',vector_case(['0.01'],10**9));add('one_piece',vector_case(['1000000.00'],1))
        for index in range(16):
            a=[f'{(cents:=rng.randint(1,10000))//100}.{cents%100:02}' for _ in range(rng.randint(1,8))]
            add(f'random_{index:02}',vector_case(a,rng.randint(1,30)))
        add('many_equal',vector_case(['1000000.00']*25000,10**9))
    elif source==20:
        add('largest_time','1 1000000000\n1000000 1\n');add('smallest_time','1 1\n0 1000000\n')
        for index in range(18):
            n=rng.randint(1,12);volume=rng.randint(1,1000)
            add(f'random_{index:02}',f'{n} {volume}\n'+'\n'.join(f'{rng.randint(0,30)} {rng.randint(1,20)}' for _ in range(n))+'\n')
        add('simultaneous_openings','25000 1000000000\n'+'1000000 1\n'*25000)
        add('many_opening_times','25000 1000000000\n'+'\n'.join(f'{i} {i%7+1}' for i in range(25000))+'\n')
    elif source==23:
        add('minimum',batch([(4,1),(4,2)]));add('extremes',batch([(20,25),(20,26),(10**9,10**18),(10**9,1),(10**9,62500000000000000)]))
        for index in range(18):add(f'random_{index:02}',batch([(2*(half:=rng.randint(2,500)),rng.randint(1,half*half+10)) for _ in range(rng.randint(1,10))]))
        add('max_queries',batch([(10**9,62500000000000000),(10**9,10**18)]*5000))
    elif source==24:
        add('zero_and_small',batch([(1,1,0),(1,1,1),(1,1,8),(1,1,9)]));add('extremes',batch([(1,1,10**18),(10**9,10**9,10**18)]))
        for index in range(18):add(f'random_{index:02}',batch([(rng.randint(1,50),rng.randint(1,50),rng.randint(0,5000)) for _ in range(rng.randint(1,10))]))
        add('max_queries',batch([(10**9,10**9,10**18)]*10000))
    else:
        add('same_and_divisible',batch([(1,1,1),(5,5,4),(2,8,10)]));add('extremes',batch([(10**9,10**9,10**9),(1,10**9,10**9),(999999937,999999929,10**9)]))
        for index in range(18):add(f'random_{index:02}',batch([(rng.randint(1,20),rng.randint(1,20),rng.randint(1,50)) for _ in range(rng.randint(1,8))]))
        add('max_queries',batch([(999999937,999999929,10**9)]*10000))
    return cases

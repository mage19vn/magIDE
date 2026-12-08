"""High precision/oracle answers; the distributed teacher solutions use binary search."""
import bisect
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import combinations, groupby
from math import gcd, isqrt


def first_true(left,right,valid):
    while left<right:
        mid=(left+right)//2
        if valid(mid):right=mid
        else:left=mid+1
    return left


def last_true(left,right,valid):
    while right-left>1:
        mid=(left+right)//2
        if valid(mid):left=mid
        else:right=mid
    return left


def solve(source,text):
    it=iter(text.split());result=[]
    if source<=10:
        n,q=int(next(it)),int(next(it));a=[int(next(it)) for _ in range(n)]
        missing=[value-index-1 for index,value in enumerate(a)] if source==10 else None
        for _ in range(q):
            x=int(next(it));lo=bisect.bisect_left(a,x);hi=bisect.bisect_right(a,x)
            if source in (1,2):answer=lo+1 if lo<hi else -1
            elif source==3:answer=hi if lo<hi else -1
            elif source==4:answer=lo+1 if lo<n else -1
            elif source==5:answer=hi+1 if hi<n else -1
            elif source==6:answer=hi-lo
            elif source==7:answer=bisect.bisect_right(a,int(next(it)))-lo
            elif source==8:answer=a[hi-1] if hi else -1
            elif source==9:answer=min(a[max(0,lo-1):min(n,lo+1)],key=lambda value:(abs(value-x),value))
            else:answer=x+bisect.bisect_left(missing,x)
            result.append(str(answer))
    elif source in (11,21,22):
        for _ in range(int(next(it))):
            value=int(next(it))
            if source==11:answer=isqrt(value)
            elif source==21:answer=(isqrt(8*value+1)-1)//2
            else:answer=(isqrt(2*value+1)-1)//2
            result.append(str(answer))
    elif source==12:
        n,target=int(next(it)),int(next(it));a=[int(next(it)) for _ in range(n)]
        if min(a)==max(a):answer=((target+n-1)//n)*a[0]
        else:answer=first_true(0,min(a)*target,lambda time:sum(time//value for value in a)>=target)
        result.append(str(answer))
    elif source==13:
        n,k=int(next(it)),int(next(it));a=[int(next(it)) for _ in range(n)]
        if max(a)<=1000 and n<=30:answer=max((length for length in range(1,max(a)+1) if sum(value//length for value in a)>=k),default=0)
        else:answer=last_true(0,max(a)+1,lambda length:sum(value//length for value in a)>=k)
        result.append(str(answer))
    elif source==14:
        n,k=int(next(it)),int(next(it));a=sorted(int(next(it)) for _ in range(n))
        if n<=10:answer=max(min(y-x for x,y in zip(choice,choice[1:])) for choice in combinations(a,k))
        else:
            def possible(distance):
                last=a[0];used=1
                for position in a[1:]:
                    if position-last>=distance:used+=1;last=position
                return used>=k
            answer=last_true(0,a[-1]-a[0]+1,possible)
        result.append(str(answer))
    elif source==15:
        n,days=int(next(it)),int(next(it));a=[int(next(it)) for _ in range(n)]
        def possible(capacity):
            count=1;load=0
            for weight in a:
                if load+weight>capacity:count+=1;load=0
                load+=weight
            return count<=days
        if sum(a)<=1000:answer=next(capacity for capacity in range(max(a),sum(a)+1) if possible(capacity))
        else:answer=first_true(max(a),sum(a),possible)
        result.append(str(answer))
    elif source==16:
        n,hours=int(next(it)),int(next(it));a=[int(next(it)) for _ in range(n)]
        valid=lambda speed:sum((value+speed-1)//speed for value in a)<=hours
        answer=next(speed for speed in range(1,max(a)+1) if valid(speed)) if max(a)<=1000 else first_true(1,max(a),valid)
        result.append(str(answer))
    elif source in (17,19):
        with localcontext() as ctx:
            ctx.prec=60
            for _ in range(int(next(it))):
                target=Decimal(next(it))
                if source==17:answer=target.sqrt()
                else:
                    lo,hi=Decimal(0),Decimal(10000)
                    for _ in range(170):
                        mid=(lo+hi)/2
                        if mid**3+mid>=target:hi=mid
                        else:lo=mid
                    answer=(lo+hi)/2
                result.append(format(answer,'.20f'))
    elif source==18:
        n,k=int(next(it)),int(next(it));cents=[int(Decimal(next(it))*100) for _ in range(n)]
        if max(cents)==min(cents):answer=Fraction(cents[0],100*((k+n-1)//n))
        elif n<=10 and k<=60:
            candidates={Fraction(amount,100*pieces) for amount in cents for pieces in range(1,k+1)}
            answer=max(value for value in candidates if sum(Fraction(other,100)//value for other in cents)>=k)
        else:
            with localcontext() as ctx:
                ctx.prec=60;lo,hi=Decimal(0),Decimal(max(cents))/100
                for _ in range(170):
                    mid=(lo+hi)/2
                    if sum(int((Decimal(value)/100)/mid) for value in cents)>=k:lo=mid
                    else:hi=mid
                answer=Fraction(lo)
        with localcontext() as ctx:
            ctx.prec=60;result.append(format(Decimal(answer.numerator)/Decimal(answer.denominator),'.20f'))
    elif source==20:
        n,volume=int(next(it)),int(next(it));pipes=sorted((int(next(it)),int(next(it))) for _ in range(n))
        previous=0;water=0;rate=0;answer=None
        for start,items in groupby(pipes,key=lambda pair:pair[0]):
            if rate and water+rate*(start-previous)>=volume:
                answer=Fraction(previous)+Fraction(volume-water,rate);break
            water+=rate*(start-previous);previous=start;rate+=sum(value for _,value in items)
        if answer is None:answer=Fraction(previous)+Fraction(volume-water,rate)
        with localcontext() as ctx:
            ctx.prec=60;result.append(format(Decimal(answer.numerator)/Decimal(answer.denominator),'.20f'))
    elif source==23:
        for _ in range(int(next(it))):
            perimeter,area=int(next(it)),int(next(it));half=perimeter//2;limit=half//2
            if limit*(half-limit)<area:result.append('-1');continue
            width=max(1,(half-isqrt(half*half-4*area))//2)
            while width*(half-width)<area:width+=1
            while width>1 and (width-1)*(half-width+1)>=area:width-=1
            result.append(f'{width} {half-width}')
    elif source==24:
        for _ in range(int(next(it))):
            a,b,area=int(next(it)),int(next(it)),int(next(it));side_sum=a+b
            width=max(0,(isqrt(side_sum*side_sum+4*area)-side_sum)//4)
            while 2*width*side_sum+4*width*width<area:width+=1
            while width and 2*(width-1)*side_sum+4*(width-1)**2>=area:width-=1
            result.append(str(width))
    elif source==25:
        for _ in range(int(next(it))):
            a,b,k=int(next(it)),int(next(it)),int(next(it));common=a//gcd(a,b)*b
            if min(a,b)*k<=10000:
                day=count=0
                while count<k:
                    day+=1
                    if day%a==0 or day%b==0:count+=1
            else:day=first_true(0,min(a,b)*k,lambda value:value//a+value//b-value//common>=k)
            result.append(str(day))
    else:raise ValueError(source)
    # Water can stop early after the solution's time; the remaining input was already read.
    assert list(it)==[],source
    return '\n'.join(result)+'\n'


def standalone_python(source):
    from pathlib import Path
    module=Path(__file__).read_text(encoding='utf-8-sig').split('\ndef standalone_python(',1)[0]
    return module+f'\nimport sys\nsys.stdout.write(solve({source},sys.stdin.read()))\n'

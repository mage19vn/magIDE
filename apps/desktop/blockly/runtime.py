"""Standalone generator runtime; embedded verbatim in exported Python generators."""
import bisect
import copy
import hashlib
import json
import math
import sys
from pathlib import Path

RUNTIME_VERSION = "magide-blockly-1"
MAX_SIZE = 100000
MAX_BYTES = 1024 * 1024
MAX_WORK = 1000000
MAX_BITS = MAX_BYTES * 3322 // 1000
BIT_ARITY = {'bit_and':2,'bit_or':2,'bit_xor':2,'bit_not':1,'shl':2,'shr':2,
             'bit_get':2,'bit_set':2,'bit_clear':2,'bit_flip':2,'popcount':1,'bit_length':1,'lowbit':1,'bit_mask':1}


def integer_text(n):
    if n < 0: return "-" + integer_text(-n)
    if n.bit_length() < 12000: return str(n)
    half = (n.bit_length() * 30103 // 100000 + 1) // 2
    a, b = divmod(n, 10**half)
    return integer_text(a) + integer_text(b).zfill(half)


def integer_value(text):
    sign = -1 if text.startswith("-") else 1
    digits = text.lstrip("+-")
    if not digits or len(digits)>MAX_BYTES or not digits.isascii() or not digits.isdigit():
        raise ValueError("Số nguyên không hợp lệ hoặc vượt 1 MiB.")
    n = 0
    for start in range(0, len(digits), 1000):
        part = digits[start:start+1000]; n = n*10**len(part)+int(part)
    return n*sign


class SplitMix:
    def __init__(self, seed): self.state = seed & ((1<<64)-1)
    def next(self):
        mask=(1<<64)-1;self.state=(self.state+0x9e3779b97f4a7c15)&mask
        z=self.state;z=((z^(z>>30))*0xbf58476d1ce4e5b9)&mask;z=((z^(z>>27))*0x94d049bb133111eb)&mask
        return z^(z>>31)
    def below(self,n):
        if n<=0: raise ValueError("Miền ngẫu nhiên phải khác rỗng.")
        if n==1:return 0
        bits=(n-1).bit_length()
        if bits>MAX_BITS:raise ValueError("Miền ngẫu nhiên vượt quota BigNum.")
        for _ in range(128):
            value=0;remaining=bits
            while remaining>0:
                take=min(64,remaining);value=(value<<take)|(self.next()&((1<<take)-1));remaining-=take
            if value<n:return value
        raise ValueError("Không lấy được số ngẫu nhiên trong số lần thử cho phép.")
    def shuffle(self,values):
        for i in range(len(values)-1,0,-1):
            j=self.below(i+1);values[i],values[j]=values[j],values[i]
        return values


class Context:
    def __init__(self, seed, index=1, pattern="random", size_mode="auto", distribution="uniform", trace=False):
        self.seed=seed;self.index=index;self.pattern=pattern;self.size_mode=size_mode;self.distribution=distribution
        self.rng=SplitMix(seed);self.current="";self.work=0;self.parts=[];self.byte_count=0
        self.variables={};self.events=[];self.timeline=[];self.pending={};self.trace_enabled=trace;self.budgets={};self.calls=0
    def mark(self,block):
        self.current=block;self.step()
        if self.trace_enabled and len(self.events)<128:
            self.events.append(block);self.timeline.append(dict(block_id=block,step=self.work,changed=self.pending.copy()))
        self.pending.clear()
    def value(self,block,calculate):
        previous=self.current;self.mark(block)
        result=calculate();self.current=previous;return result
    def step(self,amount=1):
        self.work+=amount
        if self.work>MAX_WORK:raise ValueError("Vượt 1000000 bước/phần tử trong một Input.")
    def size(self,n):
        if type(n)is not int or not 0<=n<=MAX_SIZE:raise ValueError("Kích thước cần số nguyên trong 0…100000.")
        return n
    def checked(self,n):
        if type(n)is int and n.bit_length()>MAX_BITS:raise ValueError("Kết quả số nguyên vượt quota Input 1 MiB.")
        if isinstance(n,(list,tuple,set,dict,str)) and len(n)>MAX_SIZE:raise ValueError("Dữ liệu vượt 100000 phần tử/ký tự.")
        return n
    def ensure_room(self,count,width):
        if count*max(1,width)>MAX_BYTES:raise ValueError('Dữ liệu dự kiến vượt Input 1 MiB; giảm kích thước hoặc độ dài số.')
    def number(self,lo,hi,role="data",policy="group",name=""):
        if type(lo)is not int or type(hi)is not int or lo>hi:raise ValueError("Cận phải là số nguyên và min ≤ max.")
        self.checked(lo);self.checked(hi)
        pattern=self.pattern if policy=="group" else "random"
        if name=='m'and pattern in('graph_sparse','graph_dense'):pattern='min'if pattern=='graph_sparse'else'max'
        if name=='r'and pattern=='queries_single':pattern='min'
        if pattern=='queries_full'and name in('l','r'):pattern='min'if name=='l'else'max'
        if role=="size":
            self.size(lo);self.size(hi)
            if self.size_mode in ("min","max"):pattern=self.size_mode
            if pattern not in ("min","max","near_min","near_max"):pattern="random"
        if pattern=="min":return lo
        if pattern=="max":return hi
        if pattern=="near_min":return min(hi,lo+1)
        if pattern=="near_max":return max(lo,hi-1)
        if pattern=="zero":
            if not lo<=0<=hi:raise ValueError("Nhóm toàn 0 không thuộc cận đã khai báo.")
            return 0
        if pattern in ("positive","negative","nonzero"):
            if pattern=="positive":lo=max(1,lo)
            if pattern=="negative":hi=min(-1,hi)
            if lo>hi or pattern=="nonzero" and lo==hi==0:raise ValueError("Nhóm dấu không có giá trị hợp lệ trong miền.")
            if pattern=="nonzero" and lo<=0<=hi:
                value=lo+self.rng.below(hi-lo)
                return value+1 if value>=0 else value
        if pattern in ("even","odd"):
            parity=pattern=="odd";lo+=int((lo%2)!=parity)
            if lo>hi:raise ValueError("Cận không có số chẵn/lẻ theo nhóm.")
            return lo+2*self.rng.below((hi-lo)//2+1)
        if self.distribution=="boundary" and self.rng.below(2)==0:return lo if self.rng.below(2)==0 else hi
        if self.distribution=="near_zero":
            center=max(lo,min(hi,0));lo=max(lo,center-16);hi=min(hi,center+16)
        if self.distribution=="clustered":
            center=lo+self.rng.below(hi-lo+1);lo=max(lo,center-16);hi=min(hi,center+16)
        return lo+self.rng.below(hi-lo+1)
    def sample(self,total,count):
        self.size(count)
        if count>total:raise ValueError("Không đủ giá trị khác nhau cho số phần tử yêu cầu.")
        selected=set();values=[]
        for j in range(total-count,total):
            value=self.rng.below(j+1);value=j if value in selected else value
            selected.add(value);values.append(value)
        return self.rng.shuffle(values)
    def array(self,n,lo,hi,unique=False,order="any",policy="group"):
        self.size(n);self.step(n)
        if type(lo)is not int or type(hi)is not int or lo>hi:raise ValueError("Dãy cần cận nguyên min ≤ max.")
        self.checked(lo);self.checked(hi)
        self.ensure_room(n,max(abs(lo).bit_length(),abs(hi).bit_length())*30103//100000+3)
        if unique and hi-lo+1<n:raise ValueError("Không đủ giá trị khác nhau: mở rộng cận hoặc giảm độ dài.")
        pattern=self.pattern if policy=="group" else "random"
        if unique:
            if pattern=='positive':lo=max(lo,1)
            if pattern=='negative':hi=min(hi,-1)
            if lo>hi:raise ValueError('Nhóm dấu không có đủ phần tử khác nhau trong miền.')
        repetitive={"equal","alternating","few_distinct","palindrome","runs","sparse_zero","single_nonzero"}
        if unique and n>1 and pattern in repetitive:raise ValueError("Nhóm lặp giá trị mâu thuẫn điều kiện không trùng.")
        if (order=="ascending" and pattern=="descending" or order=="descending" and pattern=="ascending" or order!='any'and pattern in('palindrome','almost_ascending','almost_descending','mountain','valley','alternating','few_distinct','runs','sparse_zero','single_nonzero'))and n>1 and lo!=hi:raise ValueError("Nhóm phủ mâu thuẫn thứ tự bắt buộc.")
        if pattern=='random'and self.distribution=='clustered':
            width=min(hi-lo+1,max(33,n if unique else 1));lo+=self.rng.below(hi-lo-width+2);hi=lo+width-1
        if unique:
            if pattern in('even','odd'):
                start=lo+int((lo%2)!=(pattern=='odd'));values=[start+2*x for x in self.sample(max(0,(hi-start)//2+1),n)]
            elif pattern=='nonzero'and lo<=0<=hi:
                values=[lo+x for x in self.sample(hi-lo,n)];values=[x+1 if x>=0 else x for x in values]
            elif pattern in ("min","ascending"):values=list(range(lo,lo+n))
            elif pattern in ("max","descending"):values=list(range(hi-n+1,hi+1))
            else:values=[lo+x for x in self.sample(hi-lo+1,n)]
        elif pattern=="equal":values=[self.number(lo,hi,policy="pure")]*n
        elif pattern in ("alternating","few_distinct","runs"):
            choices=[self.number(lo,hi,policy="pure") for _ in range(min(3,max(1,n)))]
            values=[choices[(i//max(1,n//3) if pattern=="runs" else i)%len(choices)] for i in range(n)]
        elif pattern in ("sparse_zero","single_nonzero"):
            if not lo<=0<=hi or lo==hi==0:raise ValueError("Nhóm cần miền có 0 và số khác 0.")
            values=[0]*n
            for i in self.sample(n,min(n,1 if pattern=="single_nonzero" else max(1,n//20))):
                value=lo+self.rng.below(hi-lo);values[i]=value+1 if value>=0 else value
        else:values=[self.number(lo,hi,policy=policy) for _ in range(n)]
        if pattern=="palindrome":values=[values[min(i,n-i-1)]for i in range(n)]
        target=order if order!="any" else pattern
        if target in ("ascending","almost_ascending","mountain"):values.sort()
        if target in ("descending","almost_descending","valley"):values.sort(reverse=True)
        if target in ("almost_ascending","almost_descending") and n>1:
            i=self.rng.below(n-1);values[i],values[i+1]=values[i+1],values[i]
        if target in ("mountain","valley"):
            values=values[::2]+values[1::2][::-1]
        return values
    def permutation(self,n,start=1):
        self.size(n);self.step(n);self.ensure_room(n,max(abs(start).bit_length(),abs(start+n).bit_length())*30103//100000+3);values=list(range(start,start+n))
        if self.pattern in ("min","ascending"):return values
        if self.pattern in ("max","descending"):return values[::-1]
        return self.rng.shuffle(values)
    def string(self,n,alphabet):
        self.size(n);self.step(n)
        if not isinstance(alphabet,str) or not alphabet or any(ord(c)<32 for c in alphabet):raise ValueError("Tập ký tự chuỗi phải khác rỗng, không chứa ký tự điều khiển.")
        alphabet="".join(dict.fromkeys(alphabet))
        indices=self.array(n,0,len(alphabet)-1)
        return "".join(alphabet[i]for i in indices)
    def matrix(self,r,c,lo,hi):
        self.size(r);self.size(c);self.size(r*c)
        values=self.array(r*c,lo,hi)
        return [values[i*c:(i+1)*c]for i in range(r)]
    def intervals(self,count,lo,hi):
        self.size(count);self.step(2*count)
        if lo>hi:raise ValueError('Cận đoạn cần min ≤ max.')
        self.ensure_room(count,2*(max(abs(lo).bit_length(),abs(hi).bit_length())*30103//100000+3))
        result=[]
        for _ in range(count):
            left=self.number(lo,hi,name='l');right=self.number(left,hi,name='r');result.append([left,right])
        return result
    def points(self,count,xmin,xmax,ymin,ymax,unique=False):
        self.size(count);self.step(2*count)
        if xmin>xmax or ymin>ymax:raise ValueError('Miền tọa độ cần cận dưới ≤ cận trên.')
        self.ensure_room(count,(max(abs(xmin).bit_length(),abs(xmax).bit_length())+max(abs(ymin).bit_length(),abs(ymax).bit_length()))*30103//100000+6)
        if unique:
            width=xmax-xmin+1;height=ymax-ymin+1
            return [[xmin+v//height,ymin+v%height]for v in self.sample(width*height,count)]
        return [[self.number(xmin,xmax),self.number(ymin,ymax)]for _ in range(count)]
    def tree(self,n,start=1,weighted=False,lo=1,hi=100):
        self.size(n);self.step(n)
        if not n:raise ValueError("Cây phải có ít nhất một đỉnh.")
        self.ensure_room(n-1,2*(max(abs(start).bit_length(),abs(start+n).bit_length())*30103//100000+2)+(max(abs(lo).bit_length(),abs(hi).bit_length())*30103//100000+2 if weighted else 0)+1)
        vertices=list(range(start,start+n))
        if self.pattern not in ("min","max","tree_path","tree_star","tree_balanced"):self.rng.shuffle(vertices)
        edges=[]
        for i in range(1,n):
            parent=i-1 if self.pattern in ("max","tree_path") else 0 if self.pattern in ("min","tree_star") else (i-1)//2 if self.pattern=="tree_balanced" else self.rng.below(i)
            edge=[vertices[parent],vertices[i]]
            if weighted:edge.append(self.number(lo,hi))
            edges.append(edge)
        return edges
    def graph(self,n,m,start=1,directed=False,connected=False,dag=False,weighted=False,lo=1,hi=100):
        self.size(n);self.size(m);self.step(n+m)
        if not n:raise ValueError("Đồ thị phải có ít nhất một đỉnh.")
        self.ensure_room(m,2*(max(abs(start).bit_length(),abs(start+n).bit_length())*30103//100000+2)+(max(abs(lo).bit_length(),abs(hi).bit_length())*30103//100000+2 if weighted else 0)+1)
        directed=directed or dag;upper=not directed or dag;capacity=n*(n-1)//(2 if upper else 1)
        if not 0<=m<=capacity or connected and m<n-1:raise ValueError("Số cạnh không phù hợp số đỉnh/điều kiện liên thông.")
        def rank(a,b):
            if upper:
                a,b=min(a,b),max(a,b);return a*(2*n-a-1)//2+b-a-1
            return a*(n-1)+b-(b>a)
        def decode(value):
            if not upper:
                a,b=divmod(value,n-1);return a,b+(b>=a)
            low,high=0,n-1
            while low<high:
                mid=(low+high+1)//2
                if mid*(2*n-mid-1)//2<=value:low=mid
                else:high=mid-1
            return low,low+1+value-low*(2*n-low-1)//2
        mandatory=set()
        if connected:
            for i in range(1,n):
                parent=i-1 if self.pattern=='tree_path'else 0 if self.pattern=='tree_star'else(i-1)//2 if self.pattern=='tree_balanced'else self.rng.below(i);a,b=parent,i
                if directed and not dag and self.rng.below(2):a,b=b,a
                mandatory.add(rank(a,b))
        blocked=sorted(mandatory);indices=list(blocked)
        for value in self.sample(capacity-len(blocked),m-len(blocked)):
            low,high=value,value+len(blocked)
            while low<high:
                mid=(low+high)//2
                if mid+1-bisect.bisect_right(blocked,mid)>value:high=mid
                else:low=mid+1
            indices.append(low)
        vertices=list(range(start,start+n));self.rng.shuffle(vertices);self.rng.shuffle(indices)
        result=[]
        for value in indices:
            a,b=decode(value);row=[vertices[a],vertices[b]]
            if weighted:row.append(self.number(lo,hi))
            result.append(row)
        return result
    def choice(self,values,weights=None):
        if isinstance(values,(set,dict)):values=list(self.iterable(values))
        if not values:raise ValueError("Không thể chọn trong tập rỗng.")
        if not weights:return values[self.rng.below(len(values))]
        if len(values)!=len(weights) or any(type(w)is not int or w<0 for w in weights) or sum(weights)<=0:raise ValueError("Trọng số phải nguyên không âm, có tổng dương, khớp số lựa chọn.")
        pick=self.rng.below(sum(weights))
        for value,weight in zip(values,weights):
            if pick<weight:return value
            pick-=weight
    def canonical(self,value):
        if type(value)is int:return "int",value
        if isinstance(value,str):return "str",value
        if isinstance(value,tuple):return "tuple",tuple(self.canonical(x)for x in value)
        raise ValueError("Tập ngẫu nhiên chỉ hỗ trợ số, chuỗi hoặc tuple có thứ tự xác định.")
    def arith(self,op,a,b):
        if op=="+":value=a+b
        elif op=="-":value=a-b
        elif op=="*":
            if isinstance(a,(list,str)) or isinstance(b,(list,str)):
                seq,n=(a,b)if isinstance(a,(list,str))else(b,a)
                self.size(len(seq)*max(0,n))
            elif a and b and abs(a).bit_length()+abs(b).bit_length()-1>MAX_BITS:raise ValueError("Phép nhân vượt quota BigNum.")
            value=a*b
        elif op=="^":
            if type(b)is not int or b<0:raise ValueError("Số mũ phải là số nguyên không âm.")
            if abs(a)>1 and (abs(a).bit_length()-1)*b>MAX_BITS:raise ValueError("Lũy thừa vượt quota BigNum.")
            value=pow(a,b)
        else:
            if not b:raise ValueError("Không được chia cho 0.")
            q=abs(a)//abs(b)*(-1 if(a<0)!=(b<0)else 1);value=a-q*b if op=="%"else q
        return self.checked(value)
    def bits(self,name,*args):
        if name not in BIT_ARITY or len(args)!=BIT_ARITY[name]:raise ValueError('Phép bit sai tên hoặc số tham số: '+name)
        if any(type(value)is not int for value in args):raise ValueError('Phép bit chỉ nhận số nguyên, không nhận đúng/sai hoặc số thực.')
        self.step()
        for value in args:self.checked(value)
        a=args[0]
        if name=='bit_mask':
            if not 0<=a<=MAX_BITS:raise ValueError('Độ rộng mặt nạ phải không âm và nằm trong quota BigNum.')
            value=(1<<a)-1
        elif name=='bit_not':value=~a
        elif name=='popcount':value=a.bit_count()
        elif name=='bit_length':value=a.bit_length()
        elif name=='lowbit':value=a&-a
        else:
            b=args[1]
            if name in('shl','shr','bit_get','bit_set','bit_clear','bit_flip')and b<0:raise ValueError('Vị trí bit và số lần dịch phải là số nguyên không âm.')
            if name=='bit_and':value=a&b
            elif name=='bit_or':value=a|b
            elif name=='bit_xor':value=a^b
            elif name=='shl':
                if a and a.bit_length()+b>MAX_BITS:raise ValueError('Dịch trái vượt quota BigNum.')
                value=a<<b if a else 0
            elif name=='shr':value=(-1 if a<0 else 0)if b>=a.bit_length()else a>>b
            elif name=='bit_get':value=((-1 if a<0 else 0)if b>=a.bit_length()else a>>b)&1
            else:
                if b>=MAX_BITS:raise ValueError('Vị trí bit vượt quota BigNum.')
                mask=1<<b
                value=a|mask if name=='bit_set'else a&~mask if name=='bit_clear'else a^mask
        return self.checked(value)
    def builtin(self,name,*args):
        if name in BIT_ARITY:return self.bits(name,*args)
        if name=="set":return set(args[0])if args else set()
        if name=="map":return {}
        if name=="list":return self.checked(list(self.iterable(args[0])))if args else []
        if name=="choice":return self.choice(*args)
        if name=="rand":return self.number(*args,policy="pure")
        if name=="range":return list(self.range(*args))
        if name=="str":return self.format(args[0])
        functions={"len":len,"min":min,"max":max,"abs":abs,"sum":sum,"gcd":math.gcd,"sorted":sorted,"reversed":lambda a:list(reversed(a)),"contains":lambda a,b:b in a}
        if name not in functions:raise ValueError("Hàm không được hỗ trợ: "+name)
        return self.checked(functions[name](*args))
    def iterable(self,value):
        if isinstance(value,(set,dict)):return sorted(value,key=self.canonical)
        if not isinstance(value,(list,tuple,str,range)):raise ValueError('Vòng lặp cần danh sách, chuỗi, tập hợp hoặc ánh xạ.')
        self.size(len(value));return value
    def range(self,start,end=None,step=1):
        if end is None:start,end=0,start-1
        if type(start)is not int or type(end)is not int or type(step)is not int or step==0:raise ValueError("Vòng lặp cần cận nguyên và bước khác 0.")
        values=range(start,end+(1 if step>0 else -1),step)
        self.size(len(values));return values
    def budget_init(self,name,total):
        if type(total)is not int or not 0<=total<=MAX_WORK:raise ValueError("Tổng ngân sách phải trong 0…1000000.")
        self.budgets[name]=total
    def budget_use(self,name,amount):
        if name not in self.budgets:raise ValueError("Ngân sách chưa được khai báo: "+name)
        if type(amount)is not int or not 0<=amount<=self.budgets[name]:raise ValueError("Vượt tổng ngân sách "+name)
        self.budgets[name]-=amount
    def budget_number(self,name,lo,hi,remaining,reserve):
        if name not in self.budgets:raise ValueError("Ngân sách chưa được khai báo: "+name)
        if remaining<0 or reserve<0:raise ValueError("Dự trữ ngân sách không được âm.")
        hi=min(hi,self.budgets[name]-remaining*reserve)
        if lo>hi:raise ValueError("Không đủ ngân sách cho các case còn lại: "+name)
        value=self.number(lo,hi,"size");self.budget_use(name,value);return value
    def capture(self,name,value):
        self.checked(value)
        if self.trace_enabled and(len(self.variables)<60 or name in self.variables):
            sample=value
            if isinstance(value,set):sample=sorted(value,key=self.canonical)[:8]
            if isinstance(value,dict):sample=list(value.items())[:8]
            if isinstance(value,(list,tuple)):sample=value[:8]
            self.variables[name]={"type":type(value).__name__,"preview":self.format(sample)[:200],"size":len(value)if hasattr(value,"__len__")else None}
            self.pending[name]=self.variables[name]
        return value
    def checkpoint(self,variables):return dict(variables=copy.deepcopy(variables),parts=len(self.parts),bytes=self.byte_count,budgets=self.budgets.copy())
    def restore(self,state):
        del self.parts[state['parts']:];self.byte_count=state['bytes'];self.budgets=state['budgets'].copy()
    def format(self,value):
        if type(value)is int:return integer_text(value)
        if isinstance(value,bool):return "1"if value else"0"
        if isinstance(value,(list,tuple)):
            parts=[];size=0
            for item in value:
                text=self.format(item);size+=len(text.encode('utf-8'))+1
                if size>MAX_BYTES:raise ValueError("Một dòng Input vượt 1 MiB.")
                parts.append(text)
            return " ".join(parts)
        if isinstance(value,(set,dict)):raise ValueError("Hãy sắp/xuất list từ set/map trước khi ghi Input để thứ tự xác định.")
        return str(value)
    def write(self,value="",mode="line"):
        if mode=="rows":
            for row in value:self.write(row)
            return
        text=self.format(value)
        if mode=="value":text=(" "if self.parts and not self.parts[-1].endswith("\n")else"")+text
        else:text=(" "if self.parts and not self.parts[-1].endswith("\n")and text else"")+text+"\n"
        self.byte_count+=len(text.encode('utf-8'))
        if self.byte_count>MAX_BYTES:raise ValueError("Input vượt 1 MiB.")
        self.parts.append(text)
    def finish(self):
        text="".join(self.parts)
        if text and not text.endswith("\n"):text+="\n"
        if len(text.encode('utf-8'))>MAX_BYTES:raise ValueError("Input vượt 1 MiB.")
        return text
    def enter(self):
        self.calls+=1;self.step()
        if self.calls>64:raise ValueError("Lời gọi hàm lồng quá 64 mức.")
    def leave(self):self.calls-=1
    def typed_return(self,value,kind):
        valid=kind=='any'or kind=='int'and type(value)is int or kind=='bool'and type(value)is bool or kind=='str'and isinstance(value,str)or kind.startswith('list[')and isinstance(value,list)or kind.startswith('set[')and isinstance(value,set)or kind.startswith('dict[')and isinstance(value,dict)
        if not valid:raise ValueError('Kiểu trả về của hàm cần '+kind+', đang là '+type(value).__name__)
        return self.checked(value)


def run_generator(generate):
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8',newline='\n')
    if hasattr(sys.stderr,'reconfigure'):sys.stderr.reconfigure(encoding='utf-8',newline='\n')
    seed=integer_value(sys.argv[1])if len(sys.argv)>1 else 2027
    index=int(sys.argv[2])if len(sys.argv)>2 else 1
    raw='' if sys.stdin.isatty() else sys.stdin.read(MAX_BYTES+1)
    context=json.loads(raw)if raw.strip()else{}
    if not context:
        seed=int(hashlib.sha256(f'{seed}:blk-random-{index:04}'.encode()).hexdigest()[:16],16)
    ctx=Context(seed,index,context.get("pattern","random"),context.get("size_mode","auto"),context.get("distribution","uniform"),context.get("trace",False))
    try:
        generate(ctx)
        output=ctx.finish()
        if ctx.trace_enabled:
            trace={"variables":ctx.variables,"blocks":ctx.events,"timeline":ctx.timeline,"steps":ctx.work}
            while len(json.dumps(trace,ensure_ascii=False).encode('utf-8'))>60000 and trace['timeline']:trace['timeline'].pop()
            while len(json.dumps(trace,ensure_ascii=False).encode('utf-8'))>60000 and trace['variables']:trace['variables'].pop(next(reversed(trace['variables'])))
            Path("blockly-trace.json").write_text(json.dumps(trace,ensure_ascii=False),encoding="utf-8")
        sys.stdout.write(output)
    except Exception as error:
        sys.stderr.write("MAGIDE_BLOCK_ERROR:"+json.dumps({"block_id":ctx.current,"message":str(error)},ensure_ascii=False)+"\n")
        raise SystemExit(1)

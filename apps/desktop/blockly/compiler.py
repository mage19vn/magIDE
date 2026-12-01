"""Validate Blockly JSON and emit a standalone Python program without executing user fields."""
from dataclasses import dataclass
import ast
import hashlib
import json
from pathlib import Path
import re

from .catalog import BY_TYPE
from . import VERSION
from .codec import pack,unpack
from .runtime import BIT_ARITY

MAX_BLOCKS=2000
MAX_WORKSPACE=2*1024*1024
BUILTINS={'len','min','max','abs','sum','gcd','sorted','reversed','set','map','list','choice','rand','range','str','contains'}|set(BIT_ARITY)
IDENT=re.compile(r'[A-Za-z][A-Za-z0-9_]{0,39}\Z')


class CompileError(ValueError):
    def __init__(self,message,block_id=''):
        super().__init__(message);self.block_id=block_id


@dataclass
class Result:
    source:str
    program_hash:str
    line_map:dict
    variables:list
    warnings:list
    features:list
    scopes:dict


def compatible(actual,expected):
    if actual=='any' or expected in ('any','auto'):return True
    if actual==expected:return True
    if expected.endswith('[any]') and actual.startswith(expected.split('[')[0]+'['):return True
    return False


def enabled(block):
    return not block.get('disabled')and block.get('enabled')is not False and not block.get('disabledReasons')


class Compiler:
    def __init__(self,workspace):
        self.workspace=workspace;self.variables={};self.functions={};self.current='';self.lines=[];self.line_map={};self.warnings=[];self.features=set();self.ids=set();self.types={};self.scopes={};self.loop=0;self.return_type=None
        try:workspace=pack(workspace)
        except ValueError as error:raise CompileError(str(error))from None
        if len(json.dumps(workspace,ensure_ascii=False).encode())>MAX_WORKSPACE:raise CompileError('Workspace không hợp lệ hoặc vượt 2 MiB.')
        workspace=unpack(workspace);self.workspace=workspace
        if not isinstance(workspace.get('variables',[]),list):raise CompileError('Danh sách biến trong workspace không hợp lệ.')
        for variable in workspace.get('variables',[]):
            if not isinstance(variable,dict):raise CompileError('Khai báo biến trong workspace không hợp lệ.')
            self.variables[str(variable.get('id',''))]=self.identifier(variable.get('name',''))
        if not isinstance(workspace.get('blocks',{}),dict):raise CompileError('Workspace thiếu cấu trúc blocks hợp lệ.')
        self.roots=workspace.get('blocks',{}).get('blocks',[])
        if not isinstance(self.roots,list):raise CompileError('Workspace thiếu danh sách block.')
        def inspect(block,depth=0):
            if not isinstance(block,dict) or depth>64:raise CompileError('Khối không hợp lệ hoặc lồng quá 64 mức.',self.current)
            if not isinstance(block.get('id'),str):raise CompileError('ID block phải là chuỗi.')
            self.current=block['id']
            if not self.current or len(self.current)>128 or self.current in self.ids:raise CompileError('ID block thiếu, trùng hoặc quá dài.',self.current)
            self.ids.add(self.current)
            if len(self.ids)>MAX_BLOCKS:raise CompileError('Workspace vượt 2000 block.',self.current)
            if not isinstance(block.get('type'),str)or block.get('type')not in BY_TYPE:raise CompileError('Không hỗ trợ block '+str(block.get('type')),self.current)
            if not all(isinstance(block.get(key,{}),dict)for key in('fields','inputs','next')):raise CompileError('Field/input/liên kết block không hợp lệ.',self.current)
            known_fields={f['name']for f in BY_TYPE[block['type']]['fields']}
            if set(block.get('fields',{}))-known_fields:raise CompileError('Khối có trường chưa được phiên bản này hỗ trợ.',self.current)
            for key in block.get('fields',{}):self.field(block,key)
            if any(key in block and not isinstance(block[key],bool)for key in('disabled','enabled')):raise CompileError('Trạng thái bật/tắt block không hợp lệ.',self.current)
            if 'disabledReasons'in block and(not isinstance(block['disabledReasons'],list)or not all(isinstance(x,str)for x in block['disabledReasons'])):raise CompileError('Lý do vô hiệu hóa block không hợp lệ.',self.current)
            for data in block.get('inputs',{}).values():
                if not isinstance(data,dict):raise CompileError('Đầu nối block không hợp lệ.',self.current)
                child=data.get('block')or data.get('shadow')
                if child:inspect(child,depth+1)
            child=block.get('next',{}).get('block')
            while child:
                next_child=child.get('next',{}).get('block')if isinstance(child,dict)and isinstance(child.get('next',{}),dict)else None
                if not isinstance(child,dict):raise CompileError('Liên kết tiếp theo không hợp lệ.',self.current)
                shallow=dict(child);shallow.pop('next',None);inspect(shallow,depth);child=next_child
        for root in self.roots:inspect(root)
    def fail(self,message):raise CompileError(message,self.current)
    def identifier(self,value):
        if not isinstance(value,str)or not IDENT.fullmatch(value)or value in {'True','False','None','and','or','not','if','else','for','while','in','return','break','continue','class','def','import','lambda'}:self.fail('Tên dùng chữ không dấu, số, _, bắt đầu bằng chữ; tối đa 40 ký tự: '+str(value))
        return value
    def field(self,block,key,default=None):
        spec=BY_TYPE[block['type']];defaults={f['name']:f['default']for f in spec['fields']}
        value=block.get('fields',{}).get(key,defaults.get(key,default))
        field=next((f for f in spec['fields']if f['name']==key),None)
        if field and field['kind']=='dropdown'and str(value)not in [str(option[1])for option in field['options']]:self.fail('Lựa chọn không được hỗ trợ: '+key+' = '+str(value))
        if field and field['kind']=='checkbox'and str(value).upper()not in('TRUE','FALSE','0','1'):self.fail('Ô chọn không hợp lệ: '+key)
        if isinstance(value,dict) and 'id'in value:
            if value['id']not in self.variables:self.fail('Biến đã bị xóa khỏi workspace.')
            return self.variables[value['id']]
        if not isinstance(value,(str,bool,int))and value is not None:self.fail('Giá trị field không hợp lệ: '+key)
        return str(value)if value is not None else ''
    def var(self,block):
        value=self.identifier(self.field(block,'VAR'))
        if value in BUILTINS:self.fail('Tên biến trùng hàm có sẵn: '+value)
        return value
    def yes(self,block,key):return self.field(block,key).upper()in('TRUE','1')
    def child(self,block,key):
        data=block.get('inputs',{}).get(key,{})
        return data.get('block')or data.get('shadow')
    def emit(self,text,level):
        self.lines.append('    '*level+text);self.line_map[len(self.lines)]=self.current
    def mark(self,block,level):
        self.current=block['id'];self.emit('ctx.mark('+repr(self.current)+')',level)
    def bind(self,name,kind,code,env,level,declared='auto'):
        if declared not in ('auto','any','int','bool','str','list[any]','set[any]','dict[any,any]'):self.fail('Kiểu dữ liệu không hợp lệ.')
        if not compatible(kind,declared):self.fail(f'{name}: cần {declared}, nhưng biểu thức trả {kind}.')
        kind=kind if declared=='auto'else declared
        if name in env and not compatible(kind,env[name]):self.fail(f'{name}: không đổi kiểu {env[name]} thành {kind}; chọn Linh hoạt nếu cần.')
        env[name]=kind;self.types[name]=kind
        self.emit(f'_v_{name}=ctx.capture({name!r},{code})',level)
    def expr(self,text,env,expected='any'):
        text=str(text).strip().replace('−','-').replace('×','*').replace('÷','/')
        if len(text)>4096:self.fail('Biểu thức tối đa 4096 ký tự.')
        if re.fullmatch(r'[+-]?[0-9]+',text) and len(text)>4000:
            result=(f'integer_value({text!r})','int')
        else:
            try:node=ast.parse(text.replace('^','**'),mode='eval').body
            except (SyntaxError,ValueError,RecursionError):self.fail('Biểu thức chưa hợp lệ: '+text[:120])
            if sum(1 for _ in ast.walk(node))>256:self.fail('Biểu thức có quá nhiều phép toán.')
            result=self.expression(node,env)
        if not compatible(result[1],expected):self.fail(f'Biểu thức cần {expected}, đang là {result[1]}: {text[:100]}')
        return result
    def expression(self,node,env,depth=0):
        if depth>32:self.fail('Biểu thức lồng quá sâu.')
        def sub(n):return self.expression(n,env,depth+1)
        if isinstance(node,ast.Constant):
            if type(node.value)is int:return repr(node.value),'int'
            if type(node.value)is bool:return repr(node.value),'bool'
            if isinstance(node.value,str):return repr(node.value),'str'
            if node.value is None:return 'None','none'
            self.fail('Chỉ dùng số nguyên chính xác; không dùng số thực.')
        if isinstance(node,ast.Name):
            if node.id in env:return '_v_'+node.id,env[node.id]
            if node.id in ('seed','index','group'):return {'seed':('ctx.seed','int'),'index':('ctx.index','int'),'group':('ctx.pattern','str')}[node.id]
            self.fail('Biến chưa được khai báo trong phạm vi này: '+node.id)
        if isinstance(node,ast.UnaryOp):
            code,kind=sub(node.operand)
            if isinstance(node.op,ast.Not):return '(not '+code+')','bool'
            if not compatible(kind,'int'):self.fail('Toán tử một ngôi cần số nguyên.')
            if isinstance(node.op,ast.Invert):return f'ctx.bits("bit_not",{code})','int'
            if isinstance(node.op,(ast.USub,ast.UAdd)):return '('+('-'if isinstance(node.op,ast.USub)else'+')+code+')','int'
        if isinstance(node,ast.BinOp):
            a,ak=sub(node.left);b,bk=sub(node.right)
            bit_ops={ast.BitAnd:'bit_and',ast.BitOr:'bit_or',ast.LShift:'shl',ast.RShift:'shr'}
            if type(node.op)in bit_ops:
                if not compatible(ak,'int')or not compatible(bk,'int'):self.fail('Phép bit cần hai số nguyên.')
                return f'ctx.bits({bit_ops[type(node.op)]!r},{a},{b})','int'
            operations={ast.Add:'+',ast.Sub:'-',ast.Mult:'*',ast.Div:'/',ast.FloorDiv:'/',ast.Mod:'%',ast.Pow:'^'}
            op=operations.get(type(node.op))
            if not op:self.fail('Phép toán không được hỗ trợ.')
            kind='int'
            if op=='+'and ak==bk and(ak=='str'or ak.startswith('list[')):kind=ak
            elif op=='*'and((ak=='str'or ak.startswith('list['))and bk=='int'):kind=ak
            elif not compatible(ak,'int')or not compatible(bk,'int'):self.fail('Phép toán cần số nguyên hoặc phép ghép list/chuỗi phù hợp.')
            return f'ctx.arith({op!r},{a},{b})',kind
        if isinstance(node,ast.BoolOp):
            return 'bool('+(' and 'if isinstance(node.op,ast.And)else' or ').join(sub(x)[0]for x in node.values)+')','bool'
        if isinstance(node,ast.Compare):
            operations={ast.Lt:'<',ast.LtE:'<=',ast.Gt:'>',ast.GtE:'>=',ast.Eq:'==',ast.NotEq:'!=',ast.In:'in',ast.NotIn:'not in'}
            result=sub(node.left)[0]
            for op,item in zip(node.ops,node.comparators):
                symbol=operations.get(type(op))
                if not symbol:self.fail('Phép so sánh không được hỗ trợ.')
                result+=' '+symbol+' '+sub(item)[0]
            return '('+result+')','bool'
        if isinstance(node,ast.IfExp):
            test,_=sub(node.test);a,ak=sub(node.body);b,bk=sub(node.orelse)
            return f'({a} if {test} else {b})',ak if ak==bk else'any'
        if isinstance(node,(ast.List,ast.Tuple,ast.Set)):
            values=[sub(x)for x in node.elts];kind=values[0][1]if values and all(v[1]==values[0][1]for v in values)else'any'
            parts=','.join(v[0]for v in values)
            if isinstance(node,ast.List):return 'ctx.checked(['+parts+'])','list['+kind+']'
            if isinstance(node,ast.Tuple):return '('+parts+(','if len(values)==1 else'')+')','tuple'
            return 'ctx.checked({'+parts+'})','set['+kind+']'
        if isinstance(node,ast.Dict):
            if any(k is None for k in node.keys):self.fail('Không dùng mở rộng ** trong biểu thức map.')
            return 'ctx.checked({'+','.join(sub(k)[0]+':'+sub(v)[0]for k,v in zip(node.keys,node.values))+'})','dict[any,any]'
        if isinstance(node,ast.Subscript):
            target,kind=sub(node.value);index,_=sub(node.slice)
            if kind not in('any','str','tuple')and not kind.startswith(('list[','dict[')):self.fail('Chỉ truy cập phần tử của list/chuỗi/map.')
            return f'{target}[{index}]',kind[5:-1]if kind.startswith('list[')else'str'if kind=='str'else'any'
        if isinstance(node,ast.Call)and isinstance(node.func,ast.Name)and not node.keywords:
            name=node.func.id;args=[sub(a)for a in node.args]
            if name in self.functions:
                params,returns=self.functions[name]
                if len(args)!=len(params):self.fail(f'Hàm {name} cần {len(params)} tham số, đang có {len(args)}.')
                for (_,expected),(_,actual)in zip(params,args):
                    if not compatible(actual,expected):self.fail(f'Tham số hàm {name} cần {expected}, đang là {actual}.')
                return '_fn_'+name+'(ctx'+(' ,'+','.join(a[0]for a in args)if args else'')+')',returns
            if name not in BUILTINS:self.fail('Hàm chưa được định nghĩa: '+name)
            if name in BIT_ARITY:
                if len(args)!=BIT_ARITY[name]:self.fail(f'Hàm {name} cần {BIT_ARITY[name]} tham số, đang có {len(args)}.')
                if any(not compatible(kind,'int')for _,kind in args):self.fail('Hàm '+name+' chỉ nhận số nguyên.')
                return f'ctx.bits({name!r},'+','.join(a[0]for a in args)+')','int'
            kind={'len':'int','abs':'int','sum':'int','gcd':'int','rand':'int','str':'str','set':'set[any]','map':'dict[any,any]','list':'list[any]','sorted':'list[any]','reversed':'list[any]','range':'list[int]','contains':'bool'}.get(name,'any')
            if name in('min','max'):kind=args[0][1]if args else'any'
            return f'ctx.builtin({name!r}'+(' ,'+','.join(a[0]for a in args)if args else'')+')',kind
        self.fail('Biểu thức không hỗ trợ thuộc tính, comprehension, import hoặc mã Python tùy ý. Dùng khối thuật toán/hàm Python bổ sung.')
    def value_input(self,block,key,field,env,expected='any'):
        child=self.child(block,key)
        if not child:return self.expr(self.field(block,field),env,expected)
        if not enabled(child):raise CompileError('Khối giá trị đang tắt. Bật lại hoặc bỏ kết nối để dùng công thức.',child['id'])
        previous=self.current;self.current=child['id'];self.scopes[child['id']]=dict(env);kind=child['type']
        if kind=='mag_variable':result=self.expr(self.var(child),env,expected)
        elif kind in('mag_expression',):result=self.expr(self.field(child,'EXPR'),env,expected)
        elif kind in('mag_compare','mag_arithmetic'):result=self.expr('('+self.field(child,'LEFT')+') '+self.field(child,'OP')+' ('+self.field(child,'RIGHT')+')',env,expected)
        elif kind=='mag_call':result=self.expr(self.field(child,'NAME')+'('+self.field(child,'ARGS')+')',env,expected)
        elif kind.startswith('mag_bit_'):
            operation=self.field(child,'OP')if kind in('mag_bit_binary','mag_bit_update','mag_bit_info')else{'mag_bit_not':'bit_not','mag_bit_get':'bit_get','mag_bit_mask':'bit_mask'}.get(kind)
            keys={'mag_bit_binary':['LEFT','RIGHT'],'mag_bit_not':['VALUE'],'mag_bit_get':['VALUE','BIT'],'mag_bit_update':['VALUE','BIT'],'mag_bit_info':['VALUE'],'mag_bit_mask':['WIDTH']}.get(kind)
            if not keys or operation not in BIT_ARITY:self.fail('Khối phép bit không được hỗ trợ.')
            if not compatible('int',expected):self.fail('Phép bit trả số nguyên; hãy so sánh với 0 hoặc 1 để làm điều kiện.')
            args=[self.expr(self.field(child,key),env,'int')[0]for key in keys]
            result=(f'ctx.bits({operation!r},'+','.join(args)+')','int')
        else:self.fail('Cần khối giá trị, không phải khối thực hiện.')
        self.current=previous;return f'ctx.value({child["id"]!r},lambda: {result[0]})',result[1]
    def body(self,block,key,env,level):
        child=self.child(block,key)
        if child:self.sequence(child,env,level)
        else:self.emit('pass',level)
    def sequence(self,block,env,level):
        while block:
            if not enabled(block):
                self.warnings.append('Khối “'+BY_TYPE[block['type']]['label']+'” đang tắt, sẽ không chạy.')
            else:self.statement(block,env,level)
            block=block.get('next',{}).get('block')
    def statement(self,b,env,level):
        self.mark(b,level);self.scopes[b['id']]=dict(env);kind=b['type'][4:];self.features.add(kind)
        def e(key,expected='int'):return self.expr(self.field(b,key),env,expected)[0]
        def bind(code,dtype='int'):
            self.bind(self.var(b),dtype,code,env,level)
        if kind=='assign':
            code,dtype=self.value_input(b,'VALUE','EXPR',env);self.bind(self.var(b),dtype,code,env,level,self.field(b,'TYPE'))
        elif kind=='random':bind(f'ctx.number({e("MIN")},{e("MAX")},{self.field(b,"ROLE")!r},{self.field(b,"POLICY")!r},{self.var(b)!r})')
        elif kind=='array':bind(f'ctx.array({e("LENGTH")},{e("MIN")},{e("MAX")},{self.yes(b,"UNIQUE")!r},{self.field(b,"ORDER")!r},{self.field(b,"POLICY")!r})','list[int]')
        elif kind=='permutation':bind(f'ctx.permutation({e("LENGTH")},{e("START")})','list[int]')
        elif kind=='string':bind(f'ctx.string({e("LENGTH")},{self.field(b,"ALPHABET")!r})','str')
        elif kind=='matrix':bind(f'ctx.matrix({e("ROWS")},{e("COLS")},{e("MIN")},{e("MAX")})','list[list[int]]')
        elif kind=='intervals':bind(f'ctx.intervals({e("COUNT")},{e("MIN")},{e("MAX")})','list[list[int]]')
        elif kind=='points':bind(f'ctx.points({e("COUNT")},{e("XMIN")},{e("XMAX")},{e("YMIN")},{e("YMAX")},{self.yes(b,"UNIQUE")!r})','list[list[int]]')
        elif kind in('tree','graph'):
            graph_args=(f'{e("N")},{e("M")},{e("START")},{self.yes(b,"DIRECTED")!r},{self.yes(b,"CONNECTED")!r},{self.yes(b,"DAG")!r},'if kind=='graph'else f'{e("N")},{e("START")},')
            bind(f'ctx.{kind}({graph_args}{self.yes(b,"WEIGHTED")!r},{e("WMIN")},{e("WMAX")})','list[list[int]]')
        elif kind=='choice':bind(f'ctx.choice({e("VALUES","any")},{e("WEIGHTS","any")})','any')
        elif kind=='write':
            mode=self.field(b,'MODE')
            if mode not in('line','value','rows','newline'):self.fail('Cách ghi Input không hợp lệ.')
            self.emit("ctx.write('', 'line')"if mode=='newline'else f'ctx.write({e("EXPR","any")},{mode!r})',level)
        elif kind=='template':
            text=self.field(b,'TEXT');parts=[];at=0
            for match in re.finditer(r'\{([A-Za-z][A-Za-z0-9_]*)\}',text):
                parts.append(repr(text[at:match.start()]));parts.append('ctx.format('+self.expr(match[1],env)[0]+')');at=match.end()
            parts.append(repr(text[at:]));self.emit('ctx.write('+(' + '.join(parts))+", 'value')",level)
        elif kind=='if':
            condition=self.value_input(b,'TEST','COND',env,'bool')[0]
            self.emit('if '+condition+':',level);self.body(b,'THEN',env.copy(),level+1)
            if self.child(b,'ELSE'):self.emit('else:',level);self.body(b,'ELSE',env.copy(),level+1)
        elif kind in('for','foreach','while'):
            inner=env.copy()
            if kind=='while':head='while '+e('COND','bool')+':'
            else:
                name=self.var(b);inner[name]='int'if kind=='for'else'any'
                iterator=f'ctx.range({e("FROM")},{e("TO")},{e("STEP")})'if kind=='for'else 'ctx.iterable('+e('VALUES','any')+')'
                head=f'for _v_{name} in {iterator}:'
            self.emit(head,level);self.emit('ctx.step()',level+1);self.loop+=1;self.body(b,'BODY',inner,level+1);self.loop-=1
        elif kind in('break','continue'):
            if not self.loop:self.fail('Thoát/tiếp tục chỉ dùng bên trong vòng lặp.')
            self.emit(kind,level)
        elif kind=='collection':
            name=self.var(b)
            if name not in env:self.fail('Biến chưa khai báo: '+name)
            target='_v_'+name;op=self.field(b,'OP');dtype=env[name]
            needed='set['if op in('add','discard')else'list['if op in('append','pop','sort','shuffle')else None
            if needed and dtype!='any'and not dtype.startswith(needed):self.fail(f'{name}: thao tác {op} không dùng cho {dtype}.')
            if op in('append','add','discard','remove'):line=f'{target}.{op}({e("VALUE","any")})'
            elif op in('pop','sort'):line=f'{target}.{op}()'
            elif op=='shuffle':line=f'ctx.rng.shuffle({target})'
            elif op=='put':line=f'{target}[{e("KEY","any")}]={e("VALUE","any")}'
            elif op=='delete':line=f'del {target}[{e("KEY","any")}]'
            else:self.fail('Thao tác danh sách không hợp lệ.')
            self.emit(line,level);self.emit(f'ctx.capture({name!r},{target})',level)
        elif kind=='assert':
            self.emit('if not ('+e('COND','bool')+'):',level);self.emit('raise ValueError('+repr(self.field(b,'MESSAGE'))+')',level+1)
        elif kind=='budget':self.emit(f'ctx.budget_init({self.field(b,"NAME")!r},{e("TOTAL")})',level)
        elif kind=='consume':self.emit(f'ctx.budget_use({self.field(b,"NAME")!r},{e("AMOUNT")})',level)
        elif kind=='budget_number':bind(f'ctx.budget_number({self.field(b,"NAME")!r},{e("MIN")},{e("MAX")},{e("REMAINING")},{e("RESERVE")})')
        elif kind=='retry':
            suffix=str(len(self.lines));state='_checkpoint_'+suffix
            snapshot='{'+','.join(repr(n)+':_v_'+n for n in env)+'}'
            self.emit(f'{state}=ctx.checkpoint({snapshot})',level)
            self.emit(f'for _attempt_{suffix} in ctx.range(1,ctx.size({e("TRIES")})):',level)
            self.emit('ctx.step()',level+1);self.body(b,'BODY',env.copy(),level+1)
            self.current=b['id'];self.emit('if '+e('COND','bool')+': break',level+1)
            self.emit(f'ctx.restore({state})',level+1)
            for name in env:self.emit(f'_v_{name}=copy.deepcopy({state}["variables"][{name!r}])',level+1)
            self.emit('else:',level);self.emit("raise ValueError('Thử lại đã hết số lần cho phép; kiểm tra điều kiện/cận.')",level+1)
        elif kind=='return':
            if self.return_type is None:self.fail('Trả kết quả chỉ dùng bên trong định nghĩa hàm.')
            self.emit('return ctx.typed_return('+e('EXPR',self.return_type)+','+repr(self.return_type)+')',level)
        else:self.fail('Khối này cần đặt trong ô giá trị hoặc định nghĩa hàm riêng, không nối vào luồng thực hiện.')
    def params(self,block):
        raw=self.field(block,'PARAMS').strip();result=[]
        for part in raw.split(',')if raw else[]:
            name,_,kind=part.strip().partition(':');name=self.identifier(name.strip());kind=kind.strip()or'any'
            if kind not in('any','int','bool','str','list','set','map','tuple','list[int]','list[any]'):self.fail('Kiểu tham số chưa hỗ trợ: '+kind)
            kind={'list':'list[any]','set':'set[any]','map':'dict[any,any]'}.get(kind,kind)
            if name in dict(result):self.fail('Trùng tên tham số: '+name)
            result.append((name,kind))
        return result
    def compile(self):
        roots=[b for b in self.roots if enabled(b)]
        for b in self.roots:
            if not enabled(b):self.warnings.append('Khối “'+BY_TYPE[b['type']]['label']+'” đang tắt, sẽ không chạy.')
        starts=[b for b in roots if b['type']=='mag_start']
        if len(starts)!=1:raise CompileError('Cần đúng một khối “Khi sinh một test”.',starts[0]['id']if starts else'')
        for root in roots:
            self.current=root['id']
            if root['type']in('mag_function','mag_python'):
                name=self.identifier(self.field(root,'NAME'))
                if name in BUILTINS or name in self.functions:self.fail('Tên hàm bị trùng: '+name)
                self.functions[name]=(self.params(root),self.field(root,'RETURNS'))
            elif root['type']!='mag_start':self.fail('Khối chưa được nối vào chương trình. Nối vào entry hoặc vô hiệu hóa khối này.')
            if root.get('next',{}).get('block')and root['type']in('mag_function','mag_python'):self.fail('Định nghĩa hàm cần đứng riêng, không nối các khối phía sau.')
        for root in roots:
            if root['type']not in('mag_function','mag_python'):continue
            self.current=root['id'];name=self.field(root,'NAME');params,returns=self.functions[name]
            self.emit('def _fn_'+name+'(ctx'+(' ,'+','.join('_v_'+p for p,_ in params)if params else'')+'):',0)
            self.emit('ctx.enter()',1);self.emit('try:',1);self.mark(root,2)
            if root['type']=='mag_python':
                source=self.field(root,'CODE')
                try:ast.parse('def f('+','.join(n for n,_ in params)+'):\n'+'\n'.join('    '+line for line in source.splitlines()))
                except (SyntaxError,ValueError):self.fail('Thân hàm Python chưa hợp lệ.')
                self.emit('def '+name+'('+','.join(param for param,_ in params)+'):',2)
                for line in source.splitlines():self.emit(line,3)
                self.emit('return ctx.typed_return('+name+'('+','.join('_v_'+param for param,_ in params)+'),'+repr(returns)+')',2)
            else:
                previous=self.return_type;self.return_type=returns;self.body(root,'BODY',dict(params),2);self.return_type=previous
                self.current=root['id'];self.emit("return None"if returns=='any'else"raise ValueError('Hàm chưa trả kết quả trên nhánh này.')",2)
            self.emit('finally:',1);self.emit('ctx.leave()',2);self.emit('',0)
        self.current=starts[0]['id'];self.emit('def _generate(ctx):',0);env={};self.mark(starts[0],1);self.body(starts[0],'BODY',env,1)
        self.emit("if __name__=='__main__': run_generator(_generate)",0)
        body='\n'.join(self.lines)+'\n';runtime=Path(__file__).with_name('runtime.py').read_text(encoding='utf-8')
        offset=len(runtime.splitlines())+3;source=runtime+'\n\n# PROGRAM\n'+body
        if len(source.encode())>5*1024*1024:self.fail('Chương trình vượt 5 MiB.')
        try:ast.parse(source)
        except (SyntaxError,RecursionError):self.fail('Chương trình khối chưa tạo được Python hợp lệ.')
        return Result(source,hashlib.sha256(source.encode()).hexdigest(),{k+offset:v for k,v in self.line_map.items()},[dict(name=n,type=t)for n,t in sorted(self.types.items())],self.warnings,sorted(self.features),self.scopes)


def compile_workspace(workspace):
    try:return Compiler(workspace).compile()
    except(RecursionError,OverflowError):raise CompileError('Workspace/biểu thức lồng quá sâu; hãy chia thành các hàm nhỏ.')from None

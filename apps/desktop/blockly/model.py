"""Versioned workspace defaults, examples and conversion from structured NoCode declarations."""
from copy import deepcopy
import json
from . import VERSION
from .codec import pack,unpack

class Builder:
    def __init__(self):self.index=0;self.variables={}
    def node(self,kind,fields=None,**bodies):
        self.index+=1;fields=dict(fields or {})
        if 'VAR'in fields:
            name=fields['VAR'];self.variables[name]={'name':name,'id':'v_'+name};fields['VAR']={'id':'v_'+name}
        value=dict(type='mag_'+kind,id=f'b{self.index:04}-{kind}',fields=fields)
        if bodies:value['inputs']={k:dict(block=self.chain(*v)if isinstance(v,list)else v)for k,v in bodies.items()if v}
        return value
    def chain(self,*nodes):
        if not nodes:return None
        for a,b in zip(nodes,nodes[1:]):a['next']=dict(block=b)
        return nodes[0]
    def workspace(self,body,functions=()):
        start=self.node('start',BODY=body);start.update(x=44,y=36)
        for i,f in enumerate(functions):f.update(x=560,y=36+i*300)
        return pack(dict(blocks=dict(languageVersion=0,blocks=[start,*functions]),variables=list(self.variables.values())))


EXAMPLES=[
    ('permutation','Hoán vị n','Dãy không trùng 0…n−1. Chỉ cần đổi cận n.','Dữ liệu'),
    ('array','Dãy số có cận','n và n số nguyên. Đổi cận dữ liệu thành n để có 0 ≤ aᵢ ≤ n.','Dữ liệu'),
    ('bignum','Số lớn 2^256','Số nguyên chính xác vượt 64 bit, không đi qua số thực.','Dữ liệu'),
    ('bitmask','Bitmask · bật / tắt bit','Sinh số k bit, đảo một bit và đếm bit 1. Hỗ trợ k đến 256 trong mẫu.','Dữ liệu'),
    ('matrix','Ma trận','r c và r hàng dữ liệu; cấu trúc ghi Input rõ ràng.','Dữ liệu'),
    ('graph','Đồ thị liên thông','Sinh số cạnh theo n, không khuyên hoặc trùng cạnh.','Cấu trúc'),
    ('tree_queries','Cây + truy vấn · nhiều case','Dự trữ tổng n/q cho các case còn lại, ghi cây và truy vấn.','Cấu trúc'),
    ('stateful','Truy vấn thêm / xóa hợp lệ','Dùng set, điều kiện và vòng lặp để xóa đúng phần tử đang tồn tại.','Thuật toán'),
    ('functions','Hàm & đệ quy','Định nghĩa Fibonacci có tham số và kết quả, gọi lại chính hàm.','Thuật toán'),
    ('empty','Trang trống','Bắt đầu từ một entry, tự ghép chương trình của bạn.','Tự tạo'),
]


def example(key):
    b=Builder();n=b.node
    def rand(name,lo,hi,role='size'):return n('random',dict(VAR=name,MIN=str(lo),MAX=str(hi),ROLE=role))
    def write(expr,mode='line'):return n('write',dict(EXPR=expr,MODE=mode))
    if key in ('array','permutation'):
        data=n('permutation',dict(VAR='a',LENGTH='n',START='0'))if key=='permutation'else n('array',dict(VAR='a',LENGTH='n',MIN='-100',MAX='100',UNIQUE='FALSE'))
        body=[rand('n',1,100),data,write('n'),write('a')]
    elif key=='bignum':body=[rand('x',0,'2^256-1','data'),write('x')]
    elif key=='bitmask':body=[rand('k',1,256),n('assign',dict(VAR='mask'),VALUE=n('bit_mask',dict(WIDTH='k'))),rand('x',0,'mask','data'),n('assign',dict(VAR='changed'),VALUE=n('bit_update',dict(VALUE='x',BIT='k-1',OP='bit_flip'))),n('assign',dict(VAR='ones'),VALUE=n('bit_info',dict(VALUE='x',OP='popcount'))),write('k'),write('[x,changed,ones]')]
    elif key=='matrix':body=[rand('r',1,20),rand('c',1,20),n('matrix',dict(VAR='a',ROWS='r',COLS='c',MIN='-100',MAX='100')),write('[r,c]'),write('a','rows')]
    elif key=='graph':body=[rand('n',2,30),rand('m','n-1','min(200,n*(n-1)/2)'),n('graph',dict(VAR='edges',N='n',M='m',CONNECTED='TRUE')),write('[n,m]'),write('edges','rows')]
    elif key=='tree_queries':
        case=[n('budget_number',dict(VAR='n',NAME='n',MIN='1',MAX='40',REMAINING='T-i',RESERVE='1')),
              n('budget_number',dict(VAR='q',NAME='q',MIN='1',MAX='60',REMAINING='T-i',RESERVE='1')),
              n('tree',dict(VAR='edges',N='n')),write('[n,q]'),write('edges','rows'),
              n('for',dict(VAR='j',FROM='1',TO='q'),BODY=[rand('u',1,'n','data'),rand('v',1,'n','data'),write('[u,v]')])]
        body=[rand('T',1,3),n('budget',dict(NAME='n',TOTAL='80')),n('budget',dict(NAME='q',TOTAL='100')),write('T'),n('for',dict(VAR='i',FROM='1',TO='T'),BODY=case)]
    elif key=='stateful':
        add=[rand('x',0,100,'data'),n('collection',dict(VAR='S',OP='add',VALUE='x')),write('[1,x]')]
        remove=[n('choice',dict(VAR='x',VALUES='S')),n('collection',dict(VAR='S',OP='discard',VALUE='x')),write('[2,x]')]
        body=[rand('q',1,40),n('assign',dict(VAR='S',EXPR='set()')),write('q'),n('for',dict(VAR='i',FROM='1',TO='q'),BODY=[rand('kind',1,2,'data'),n('if',dict(COND='len(S) == 0 or kind == 1'),THEN=add,ELSE=remove)])]
    elif key=='functions':
        function=n('function',dict(NAME='fib',PARAMS='x:int',RETURNS='int'),BODY=[n('if',dict(COND='x <= 1'),THEN=[n('return',dict(EXPR='x'))]),n('return',dict(EXPR='fib(x-1) + fib(x-2)'))])
        body=[rand('n',0,12),n('assign',dict(VAR='answer',EXPR='fib(n)')),write('[n,answer]')]
        return b.workspace(body,[function])
    elif key=='empty':body=[]
    else:raise ValueError('Mẫu Blockly không tồn tại: '+key)
    return b.workspace(body)


def defaults():
    return dict(schema_version=1,compiler_version=VERSION,blockly_version='13.5.0',runtime_version='magide-blockly-1',
                workspace=example('permutation'),viewport={},seed=2027,seed_expression='2027',total_count=10,
                strategy='balanced',groups=[],distribution='uniform',trace=False)


def check_settings(value):
    if not isinstance(value,dict)or value.get('schema_version',1)!=1:raise ValueError('Không hỗ trợ phiên bản chương trình Blockly này; dữ liệu gốc được giữ nguyên.')
    if str(value.get('compiler_version','1.0.0')).split('.')[0]!='1'or value.get('runtime_version','magide-blockly-1')!='magide-blockly-1':raise ValueError('Bộ sinh cần phiên bản compiler/runtime khác; dữ liệu gốc được giữ nguyên.')
    if not isinstance(value.get('workspace'),dict):raise ValueError('Bộ sinh thiếu workspace Blockly.')
    value=dict(value,workspace=pack(value['workspace']))
    if len(json.dumps(value,ensure_ascii=False).encode())>8*1024*1024:raise ValueError('Bộ sinh Blockly vượt 8 MiB (workspace và nguồn Python).')
    return deepcopy(value)


def unsupported_blocks(workspace):
    from .catalog import BY_TYPE
    result=[]
    def inspect(value):
        if not isinstance(value,dict):return
        if not isinstance(value.get('type'),str)or value.get('type')not in BY_TYPE:result.append((value.get('id',''),str(value.get('type'))))
        else:
            fields=value.get('fields',{})
            if isinstance(fields,dict):
                specs={f['name']:f for f in BY_TYPE[value['type']]['fields']}
                for name,data in fields.items():
                    field=specs.get(name)
                    if not field or field['kind']=='dropdown'and str(data)not in [str(option[1])for option in field['options']]:result.append((value.get('id',''),value['type']+' / '+name))
        inputs=value.get('inputs',{})
        if isinstance(inputs,dict):
            for data in inputs.values():
                if isinstance(data,dict):
                    for key in('block','shadow'):
                        if data.get(key):inspect(data[key])
        after=value.get('next',{})
        while isinstance(after,dict)and isinstance(after.get('block'),dict):
            child=after['block'];after=child.get('next',{});copy=dict(child);copy.pop('next',None);inspect(copy)
    data=workspace.get('blocks',{})if isinstance(workspace,dict)else{}
    for value in data.get('blocks',[])if isinstance(data,dict)and isinstance(data.get('blocks',[]),list)else[]:inspect(value)
    return result


def from_nocode(fields,budgets=None):
    b=Builder();n=b.node;level=0;budgets=budgets or{};names=set();dimension_names=set();budget_declarations={}
    def inspect(items,inherited=frozenset(),depth=0,record=False):
        local=set(inherited)
        for f in items:
            name=f['name'];names.add(name)
            if name in local:raise ValueError('Chuyển sang Blockly chưa hỗ trợ biến che khuất trong khối con: '+name+'. Hãy đổi tên biến đó trước; cấu hình NoCode được giữ nguyên.')
            local.add(name)
            for key in('length','rows','cols','vertices','edges','count'):
                if key in f:
                    import re
                    dimension_names.update(re.findall(r'[A-Za-z][A-Za-z0-9_]*',str(f[key])))
            if f['type']=='int'and name in budgets:
                budget_declarations[name]=budget_declarations.get(name,0)+1
                if depth>1 or record:raise ValueError('Ngân sách lồng nhiều mức/cột bảng cần ghép khối ngân sách thủ công; không tự bỏ ràng buộc '+name+'.')
            if f['type']=='repeat':inspect(f['fields'],local,depth+1)
            for variant in f.get('variants',[]):inspect(variant['fields'],local,depth,True)
    inspect(fields)
    if any(budget_declarations.get(key)!=1 for key in budgets):raise ValueError('Chỉ chuyển tự động ngân sách có đúng một khai báo số nguyên; cấu hình NoCode vẫn được giữ.')
    def fresh(prefix):
        nonlocal level
        level+=1;name=prefix+str(level)
        while name in names:level+=1;name=prefix+str(level)
        names.add(name);return name
    def convert(fields,remaining='0'):
        nonlocal level
        result=[]
        for index,f in enumerate(fields):
            kind=f['type'];name=f['name'];field=dict(VAR=name)
            if kind=='int':
                field.update(MIN=str(f['min']),MAX=str(f['max']),ROLE='size'if f.get('role')=='size'or name in dimension_names else'data')
                if name in budgets:
                    from ..math_input import normalize_math
                    try:reserve=normalize_math(str(f['min']))
                    except ValueError:raise ValueError('Cận dưới ngân sách phụ thuộc biến cần ghép thủ công để chọn dự trữ đúng: '+name)from None
                    field.pop('ROLE',None);field.pop('POLICY',None)
                    field.update(NAME=name,REMAINING=remaining,RESERVE=reserve);node=n('budget_number',field)
                else:node=n('random',field)
            elif kind=='array':field.update(LENGTH=str(f['length']),MIN=str(f['min']),MAX=str(f['max']),UNIQUE='TRUE'if f.get('unique')else'FALSE',ORDER=f.get('order','any'));node=n('array',field)
            elif kind=='string':field.update(LENGTH=str(f['length']),ALPHABET=f['alphabet']);node=n('string',field)
            elif kind=='matrix':field.update(ROWS=str(f['rows']),COLS=str(f['cols']),MIN=str(f['min']),MAX=str(f['max']));node=n('matrix',field)
            elif kind=='permutation':field.update(LENGTH=str(f['length']),START=str(f.get('start',1)));node=n('permutation',field)
            elif kind in('tree','graph'):
                weight=f.get('weight',{});field.update(N=str(f['vertices']),START='1',WEIGHTED='TRUE'if weight else'FALSE',WMIN=str(weight.get('min',1)),WMAX=str(weight.get('max',100)))
                if kind=='graph':field.update(M=str(f['edges']),DIRECTED='TRUE'if f.get('directed')else'FALSE',CONNECTED='TRUE'if f.get('connected')else'FALSE',DAG='TRUE'if f.get('dag')else'FALSE')
                node=n(kind,field)
            elif kind=='repeat':
                counter=fresh('case_');result.append(n('for',dict(VAR=counter,FROM='1',TO=str(f['count'])),BODY=convert(f['fields'],'('+str(f['count'])+'-'+counter+')')));continue
            elif kind=='records':
                selector=fresh('variant_');counter=fresh('record_');branches=None
                for j,variant in reversed(list(enumerate(f['variants']))):
                    columns=[]
                    for c in variant['fields']:columns.append(n('random',dict(VAR=c['name'],MIN=str(c['min']),MAX=str(c['max']),ROLE='data')))
                    values=([repr(variant['prefix'])]if variant.get('prefix')else[])+[c['name']for c in variant['fields']]
                    columns.append(n('write',dict(EXPR='['+','.join(values)+']')))
                    branches=n('if',dict(COND=selector+' == '+str(j)),THEN=columns,ELSE=[branches]if branches else[])
                result.append(n('for',dict(VAR=counter,FROM='1',TO=str(f['count'])),BODY=[n('random',dict(VAR=selector,MIN='0',MAX=str(len(f['variants'])-1),ROLE='data',POLICY='pure')),branches]));continue
            else:raise ValueError('Chưa chuyển được loại NoCode: '+kind)
            result.append(node)
            mode='rows'if kind in('matrix','tree','graph')else'value'if index+1<len(fields)and fields[index+1].get('join_previous')else'line'
            result.append(n('write',dict(EXPR=name,MODE=mode)))
        return result
    return b.workspace([n('budget',dict(NAME=name,TOTAL=str(total)))for name,total in budgets.items()]+convert(fields))

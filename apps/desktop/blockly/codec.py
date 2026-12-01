"""Flat, lossless storage for Blockly state: long statement chains must not overflow JSON stacks."""
from copy import deepcopy


def pack(workspace):
    if not isinstance(workspace,dict):raise ValueError('Workspace cần đối tượng JSON.')
    if workspace.get('magide_graph')==1:
        unpack(workspace)
        return deepcopy(workspace)
    container=workspace.get('blocks',{})
    if not isinstance(container,dict)or not isinstance(container.get('blocks',[]),list):raise ValueError('Workspace có danh sách blocks không hợp lệ.')
    roots=container.get('blocks',[]);queue=list(roots);nodes=[];seen=set()
    for block in queue:
        if not isinstance(block,dict)or not isinstance(block.get('id'),str):raise ValueError('Block cần ID chuỗi hợp lệ.')
        identity=block['id']
        if identity in seen:raise ValueError('ID block trùng hoặc liên kết có chu trình: '+identity)
        seen.add(identity)
        if len(seen)>2000:raise ValueError('Workspace vượt 2000 block.')
        node={key:deepcopy(value)for key,value in block.items()if key not in('inputs','next')}
        inputs=block.get('inputs',{})
        if not isinstance(inputs,dict):raise ValueError('Đầu nối block không hợp lệ.')
        if inputs:
            node['inputs']={}
            for name,data in inputs.items():
                if not isinstance(data,dict):raise ValueError('Đầu nối block không hợp lệ.')
                item={key:deepcopy(value)for key,value in data.items()if key not in('block','shadow')}
                for key in('block','shadow'):
                    if data.get(key):
                        child=data[key]
                        if not isinstance(child,dict)or not isinstance(child.get('id'),str):raise ValueError('Liên kết block không hợp lệ.')
                        item[key]=child['id'];queue.append(child)
                node['inputs'][name]=item
        after=block.get('next',{})
        if not isinstance(after,dict):raise ValueError('Liên kết block tiếp theo không hợp lệ.')
        if after.get('block'):
            child=after['block']
            if not isinstance(child,dict)or not isinstance(child.get('id'),str):raise ValueError('Liên kết tiếp theo cần block có ID.')
            node['next']=dict(block=child['id']);queue.append(child)
        nodes.append(node)
    result={key:deepcopy(value)for key,value in workspace.items()if key not in('blocks','magide_graph','roots')}
    result.update(magide_graph=1,roots=[block['id']for block in roots],blocks={**{k:deepcopy(v)for k,v in container.items()if k!='blocks'},'blocks':nodes})
    return result


def unpack(workspace):
    if not isinstance(workspace,dict):raise ValueError('Workspace không hợp lệ.')
    if workspace.get('magide_graph')!=1:return workspace
    container=workspace.get('blocks',{})
    if not isinstance(container,dict)or not isinstance(container.get('blocks'),list)or not isinstance(workspace.get('roots'),list):raise ValueError('Định dạng graph workspace không hợp lệ.')
    raw=container['blocks']
    if len(raw)>2000:raise ValueError('Workspace vượt 2000 block.')
    nodes={};edges={};parents={}
    for block in raw:
        if not isinstance(block,dict)or not isinstance(block.get('id'),str)or block['id']in nodes:raise ValueError('ID block thiếu hoặc bị trùng.')
        key=block['id'];nodes[key]={name:deepcopy(value)for name,value in block.items()if name not in('inputs','next')};edges[key]=[]
    for block in raw:
        key=block['id'];target=nodes[key];inputs=block.get('inputs',{})
        if not isinstance(inputs,dict)or not isinstance(block.get('next',{}),dict):raise ValueError('Liên kết graph workspace không hợp lệ.')
        def link(identity):
            if not isinstance(identity,str)or identity not in nodes:raise ValueError('Graph tham chiếu block không tồn tại.')
            edges[key].append(identity);parents[identity]=parents.get(identity,0)+1
            if parents[identity]>1:raise ValueError('Một block không thể có nhiều khối cha.')
            return nodes[identity]
        if inputs:
            target['inputs']={}
            for name,data in inputs.items():
                if not isinstance(data,dict):raise ValueError('Đầu nối graph không hợp lệ.')
                item={k:deepcopy(v)for k,v in data.items()if k not in('block','shadow')}
                for item_key in('block','shadow'):
                    if data.get(item_key)is not None:item[item_key]=link(data[item_key])
                target['inputs'][name]=item
        after=block.get('next',{}).get('block')
        if after is not None:target['next']=dict(block=link(after))
    colors={}
    for key in nodes:
        if colors.get(key)==2:continue
        stack=[(key,False)]
        while stack:
            current,finish=stack.pop()
            if finish:colors[current]=2;continue
            if colors.get(current)==1:raise ValueError('Liên kết block có chu trình.')
            if colors.get(current)==2:continue
            colors[current]=1;stack.append((current,True))
            stack.extend((child,False)for child in reversed(edges[current]))
    roots=workspace['roots']
    if not all(isinstance(key,str)and key in nodes and key not in parents for key in roots)or len(set(roots))!=len(roots):raise ValueError('Khối gốc của graph không hợp lệ.')
    # Retain unconnected blocks as roots, so the compiler can diagnose rather than silently drop them.
    roots=roots+[key for key in nodes if key not in parents and key not in roots]
    result={key:deepcopy(value)for key,value in workspace.items()if key not in('blocks','roots','magide_graph')}
    result['blocks']={**{k:deepcopy(v)for k,v in container.items()if k!='blocks'},'blocks':[nodes[key]for key in roots]}
    return result

/* MagIDE host integration. Blockly is vendored locally; programs execute only in the Rust runner. */
'use strict';
let workspace, bridge, catalog, groups, session='', applying=false, timer=null, ready=false, scopes={}, loadRevision=0;
const $=id=>document.getElementById(id);
const groupColors={};
function fieldFor(f){
 if(f.kind==='variable')return new Blockly.FieldVariable(f.default);
 if(f.kind==='dropdown')return new Blockly.FieldDropdown(f.options);
 if(f.kind==='checkbox')return new Blockly.FieldCheckbox(f.default);
 const result=new Blockly.FieldTextInput(f.default);
 if(f.kind==='multiline'){
  result.showEditor_=function(){if(bridge)bridge.editMultiline(this.getSourceBlock().id,f.name,this.getValue());};
  result.getText=function(){const value=this.getValue();return value.split('\n')[0].slice(0,48)+(value.includes('\n')||value.length>48?' …':'');};
 }else if(!['NAME','PARAMS','MESSAGE','ALPHABET'].includes(f.name)){
  const original=result.showEditor_;
  result.showEditor_=function(event){original.call(this,event);const identity=this.getSourceBlock().id;setTimeout(()=>{const input=document.querySelector('.blocklyHtmlInput'),list=$('scope-hints');if(input&&list){list.replaceChildren();for(const name of Object.keys(scopes[identity]||{})){const option=document.createElement('option');option.value=name;option.label=scopes[identity][name];list.append(option);}input.setAttribute('list','scope-hints');}},0);};
 }
 return result;
}
function registerBlocks(){
 for(const spec of catalog){
  Blockly.Blocks[spec.type]={init:function(){
   this.setColour(groupColors[spec.group]);
   const title=this.appendDummyInput('TITLE').appendField(spec.label);
   const variable=spec.fields.find(f=>f.kind==='variable');if(variable)title.appendField(fieldFor(variable),'VAR');
   const fields=spec.fields.filter(f=>f.kind!=='variable');
   if(spec.type==='mag_write'){
    title.appendField(fieldFor(fields.find(f=>f.name==='EXPR')),'EXPR');
    title.appendField(fieldFor(fields.find(f=>f.name==='MODE')),'MODE');
   }else if(spec.type==='mag_collection')for(const f of fields)this.appendDummyInput('FIELD_'+f.name).appendField(f.label).appendField(fieldFor(f),f.name);
   else for(let i=0;i<fields.length;i+=2){const row=this.appendDummyInput('FIELD_'+fields[i].name);for(const f of fields.slice(i,i+2))row.appendField(f.label).appendField(fieldFor(f),f.name);}
   if(spec.type==='mag_assign')this.appendValueInput('VALUE').appendField('hoặc nối giá trị').setCheck(null);
   if(spec.type==='mag_if')this.appendValueInput('TEST').appendField('hoặc nối điều kiện').setCheck('Boolean');
   for(const [key,label]of spec.bodies)this.appendStatementInput(key).appendField(label);
   if(spec.output)this.setOutput(true,spec.output==='Any'?null:spec.output);
   else if(!['mag_start','mag_function','mag_python'].includes(spec.type)){this.setPreviousStatement(true);this.setNextStatement(true);}
   this.setInputsInline(false);this.setTooltip(spec.tooltip||spec.label);this.setHelpUrl('');
   if(spec.type==='mag_collection')this.setOnChange(()=>{const op=this.getFieldValue('OP');for(const key of ['KEY','VALUE']){const input=this.getInput('FIELD_'+key);if(input){const show=key==='KEY'?['put','delete'].includes(op):['append','add','discard','remove','put'].includes(op);if(input.isVisible()!==show){input.setVisible(show);if(this.rendered)this.render();}}}});
  }};
 }
}
function normalize(text){return text.normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').toLowerCase();}
function toolbox(){
 const query=normalize($('search').value.trim()),advanced=$('advanced').checked;
 if(query){const matches=catalog.filter(b=>normalize(b.label+' '+b.tooltip+' '+b.type).includes(query));return {kind:'categoryToolbox',contents:[{kind:'category',name:matches.length?'Kết quả · '+matches.length:'Không có khối phù hợp',colour:'#6cbaa4',contents:matches.map(b=>({kind:'block',type:b.type}))}]};}
 return {kind:'categoryToolbox',contents:groups.filter(g=>advanced||['program','data','math','bit'].includes(g[0])).map(g=>({kind:'category',name:g[1],colour:g[2],contents:catalog.filter(b=>b.group===g[0]).map(b=>({kind:'block',type:b.type}))}))};
}
function setLibrary(visible){const box=workspace.getToolbox();if(!visible)box.clearSelection();box.setVisible(visible);$('library').setAttribute('aria-pressed',String(visible));$('library').setAttribute('aria-label',(visible?'Ẩn':'Hiện')+' thư viện khối');Blockly.svgResize(workspace);}
function updateToolbox(){workspace.updateToolbox(toolbox());$('clear-search').hidden=!$('search').value;if($('search').value.trim()){setLibrary(true);const box=workspace.getToolbox(),items=box.getToolboxItems();if(items.length)box.setSelectedItem(items[0]);}}
function status(){
 const count=workspace.getAllBlocks(false).length;$('status').textContent=count+' khối · '+(count>500?'nên thu gọn và chia thành hàm':'Ctrl+Z hoàn tác');
 $('empty-guide').hidden=count!==1||workspace.getAllBlocks(false)[0]?.type!=='mag_start';
 $('zoom').textContent=Math.round(workspace.scale*100)+'%';
 $('undo').disabled=workspace.getUndoStack().length===0;$('redo').disabled=workspace.getRedoStack().length===0;
}
function save(){
 return {session,workspace:flatten(Blockly.serialization.workspaces.save(workspace)),viewport:{scale:workspace.scale,scrollX:workspace.scrollX,scrollY:workspace.scrollY,libraryHidden:$('library').getAttribute('aria-pressed')==='false'}};
}
function flatten(state){
 if(state.magide_graph===1)return state;
 const roots=state.blocks?.blocks||[],queue=[...roots],nodes=[],seen=new Set();
 for(let at=0;at<queue.length;at++){
  const b=queue[at];if(seen.has(b.id))throw new Error('Liên kết block trùng ID');seen.add(b.id);
  const node={...b};delete node.inputs;delete node.next;
  if(b.inputs){node.inputs={};for(const [name,data]of Object.entries(b.inputs)){const item={...data};for(const key of ['block','shadow'])if(data[key]){queue.push(data[key]);item[key]=data[key].id;}node.inputs[name]=item;}}
  if(b.next?.block){queue.push(b.next.block);node.next={block:b.next.block.id};}
  nodes.push(node);
 }
 return {...state,magide_graph:1,roots:roots.map(b=>b.id),blocks:{...(state.blocks||{}),blocks:nodes}};
}
function inflate(state){
 if(state.magide_graph!==1)return state;
 const map=new Map();for(const b of state.blocks.blocks)map.set(b.id,{...b});
 for(const b of state.blocks.blocks){const node=map.get(b.id);
  if(b.inputs){node.inputs={};for(const[name,data]of Object.entries(b.inputs)){const item={...data};for(const key of ['block','shadow'])if(typeof data[key]==='string'){if(!map.has(data[key]))throw new Error('Tham chiếu khối không tồn tại');item[key]=map.get(data[key]);}node.inputs[name]=item;}}
  if(typeof b.next?.block==='string')node.next={block:map.get(b.next.block)};
 }
 const result={...state,blocks:{...state.blocks,blocks:state.roots.map(id=>map.get(id))}};delete result.magide_graph;delete result.roots;return result;
}
function flush(){if(!ready||applying)return;clearTimeout(timer);if(bridge)bridge.workspaceChanged(JSON.stringify(save()));status();}
function renameExpressions(event){
 if(event.type!=='var_rename'||!event.oldName||!event.newName)return;
 const pattern=new RegExp('\\b'+event.oldName.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'\\b','g');
 for(const b of workspace.getAllBlocks(false)){
  const root=b.getRootBlock(),params=['mag_function','mag_python'].includes(root.type)?(root.getFieldValue('PARAMS')||'').split(',').map(x=>x.split(':')[0].trim()):[];
  if(params.includes(event.oldName)){
   if(b.getField('VAR')&&b.getFieldValue('VAR')===event.varId){let local=workspace.getVariableMap().getVariable(event.oldName);if(!local)local=workspace.getVariableMap().createVariable(event.oldName);b.setFieldValue(local.getId(),'VAR');}
   continue;
  }
  for(const input of b.inputList)for(const f of input.fieldRow){
  if(f instanceof Blockly.FieldTextInput&&f.name&&!['NAME','PARAMS','CODE','MESSAGE','ALPHABET'].includes(f.name)){
   const value=f.getValue();if(typeof value==='string'){const next=value.replace(pattern,event.newName);if(next!==value)f.setValue(next);}
  }
 }
 }
}
function renameFunction(event){
 if(event.type!=='change'||event.element!=='field'||event.name!=='NAME'||!event.oldValue||!event.newValue)return;
 const root=workspace.getBlockById(event.blockId);if(!root||!['mag_function','mag_python'].includes(root.type))return;
 const pattern=new RegExp('\\b'+event.oldValue.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'(?=\\s*\\()','g');
 for(const b of workspace.getAllBlocks(false)){
  if(b.type==='mag_call'&&b.getFieldValue('NAME')===event.oldValue)b.setFieldValue(event.newValue,'NAME');
  for(const input of b.inputList)for(const f of input.fieldRow)if(f instanceof Blockly.FieldTextInput&&!['NAME','PARAMS','CODE','MESSAGE','ALPHABET'].includes(f.name)){const value=f.getValue(),next=value.replace(pattern,event.newValue);if(next!==value)f.setValue(next);}
 }
}
function load(state){
 const revision=++loadRevision;
 applying=true;Blockly.Events.disable();
 try{Blockly.serialization.workspaces.load(inflate(state.workspace||state),workspace);workspace.clearUndo();workspace.setScale(state.viewport?.scale||1);if(state.viewport&&Number.isFinite(state.viewport.scrollX))workspace.scroll(state.viewport.scrollX,state.viewport.scrollY);else workspace.scroll(0,0);}
 finally{Blockly.Events.enable();applying=false;}
 const advanced=workspace.getAllBlocks(false).some(b=>{const spec=catalog.find(s=>s.type===b.type);return spec&&!['program','data','math','bit'].includes(spec.group);});
 $('search').value='';$('clear-search').hidden=true;$('block-help').hidden=true;$('advanced').checked=advanced;workspace.updateToolbox(toolbox());setLibrary(!state.viewport?.libraryHidden);
 status();Blockly.svgResize(workspace);
 requestAnimationFrame(()=>requestAnimationFrame(()=>{if(revision!==loadRevision)return;if(state.viewport&&Number.isFinite(state.viewport.scrollX))workspace.scroll(state.viewport.scrollX,state.viewport.scrollY);else{const points=workspace.getTopBlocks(false).map(b=>b.getRelativeToSurfaceXY());if(points.length)workspace.scroll(28-Math.min(...points.map(p=>p.x)),28-Math.min(...points.map(p=>p.y)));}status();}));
}
function focusBlock(id){const block=workspace.getBlockById(id);if(block){workspace.centerOnBlock(id);block.select();workspace.highlightBlock(id);}}
function setBusy(busy){workspace.options.readOnly=busy;document.querySelectorAll('.tools button,.tools input,footer input').forEach(el=>el.disabled=busy);}
const themes={};
function setTheme(data){
 const c=data.colors;document.documentElement.style.colorScheme=data.name;
 for(const [key,value] of Object.entries(c))document.documentElement.style.setProperty('--'+key,value);
 const theme=themes[data.name]||(themes[data.name]=Blockly.Theme.defineTheme('magide-'+data.name,{base:Blockly.Themes.Classic,componentStyles:{workspaceBackgroundColour:c.bg,toolboxBackgroundColour:c.surface,toolboxForegroundColour:c.text,flyoutBackgroundColour:c.raised,flyoutForegroundColour:c.text,flyoutOpacity:1,scrollbarColour:c.muted,insertionMarkerColour:c.accent,insertionMarkerOpacity:.6,cursorColour:c.accent},fontStyle:{family:'Segoe UI, sans-serif',weight:'500',size:15},startHats:true}));
 if(workspace)workspace.setTheme(theme);return theme;
}
function init(payload){
 catalog=payload.catalog;groups=payload.groups;session=payload.session;groups.forEach(g=>groupColors[g[0]]=g[2]);registerBlocks();
 const theme=setTheme(payload.theme);
 workspace=Blockly.inject('canvas',{toolbox:toolbox(),theme,renderer:'zelos',rendererOverrides:{FIELD_BORDER_RECT_HEIGHT:32,FIELD_BORDER_RECT_X_PADDING:9,SELECTED_GLOW_SIZE:0},media:'vendor/media/',sounds:false,trashcan:true,grid:{spacing:28,length:2,colour:'#2b3f52',snap:true},zoom:{controls:false,wheel:true,startScale:1,minScale:.35,maxScale:2,scaleSpeed:1.15},move:{scrollbars:true,drag:true,wheel:true},maxBlocks:2000});
 $('loading').hidden=true;$('app').hidden=false;ready=true;load(payload.state);
 workspace.addChangeListener(event=>{if(applying)return;renameExpressions(event);renameFunction(event);status();if(event.type==='selected'){const block=workspace.getBlockById(event.newElementId),spec=block&&catalog.find(b=>b.type===block.type);$('block-help').hidden=!spec;if(spec){$('block-title').textContent=spec.label;$('block-description').textContent=spec.tooltip||'Sửa giá trị ngay trong khối; kéo đầu nối để ghép vào chương trình.';}const names=Object.keys(scopes[event.newElementId]||{});if(names.length)$('status').textContent='Biến có thể dùng: '+names.join(', ');}if(!event.isUiEvent){clearTimeout(timer);timer=setTimeout(flush,80);}});
 const observer=new ResizeObserver(()=>Blockly.svgResize(workspace));observer.observe($('canvas'));
 $('search').addEventListener('input',updateToolbox);$('advanced').addEventListener('change',updateToolbox);
 $('library').onclick=()=>{setLibrary($('library').getAttribute('aria-pressed')!=='true');flush();};
 $('clear-search').onclick=()=>{$('search').value='';updateToolbox();$('search').focus();};$('close-help').onclick=()=>{$('block-help').hidden=true;};
 $('start-data').onclick=()=>{$('search').value='';updateToolbox();setLibrary(true);const box=workspace.getToolbox();box.setSelectedItem(box.getToolboxItems()[1]);};
 $('zoom-in').onclick=()=>workspace.zoomCenter(1);$('zoom-out').onclick=()=>workspace.zoomCenter(-1);$('zoom').onclick=()=>{workspace.setScale(1);Blockly.svgResize(workspace);status();flush();};
 document.addEventListener('keydown',event=>{if(event.key==='/'&&!['INPUT','TEXTAREA'].includes(document.activeElement.tagName)){event.preventDefault();$('search').focus();}if(event.key==='Escape'&&document.activeElement===$('search')){$('search').value='';updateToolbox();$('search').blur();}});
 $('undo').onclick=()=>workspace.undo(false);$('redo').onclick=()=>workspace.undo(true);$('arrange').onclick=()=>workspace.cleanUp();$('fit').onclick=()=>workspace.zoomToFit();
 $('collapse').onclick=()=>{const roots=workspace.getTopBlocks(false),collapse=roots.some(b=>!b.isCollapsed());Blockly.Events.setGroup(true);roots.forEach(b=>b.setCollapsed(collapse));Blockly.Events.setGroup(false);};
 window.magide={save,load,flush,focusBlock,setBusy,workspace,setTheme,setScopes:value=>scopes=value,setField:(id,key,value)=>{const b=workspace.getBlockById(id);if(b){b.setFieldValue(value,key);flush();}}};status();if(bridge)bridge.editorReady();
}
window.addEventListener('DOMContentLoaded',()=>{
 if(typeof Blockly==='undefined'){$('loading').textContent='Thiếu thư viện Blockly offline. Chạy dev.cmd blockly-setup.';return;}
 new QWebChannel(qt.webChannelTransport,channel=>{bridge=channel.objects.magideBridge;bridge.initialize(value=>init(JSON.parse(value)));});
});

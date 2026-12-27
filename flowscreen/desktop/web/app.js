'use strict';
const $=id=>document.getElementById(id);
const paths={
 eye:'M2 12Q12 -3 22 12Q12 27 2 12ZM15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0',
 eyeOff:'M3 3l18 18M2 12Q5 7 8 6M12 5Q18 5 22 12l-3 4M16 18Q8 21 2 12',
 folder:'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z M3 10h18',
 movie:'M3 5h18v14H3zM10 9l5 3-5 3z',
 power:'M12 2v10M6.3 5.6a9 9 0 1 0 11.4 0',
 library:'M4 4v16M9 4v16M14 5l5-1 3 15-5 1z',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4.5 2.6Q12 12.5 12 14M12 17h.01',
 tune:'M3 7h5m4 0h9M3 17h10m4 0h4M12 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 plus:'M12 4v16M4 12h16',x:'M6 6l12 12M6 18L18 6',check:'M4 12l5 5L20 6',
 up:'M5 15l7-7 7 7',down:'M5 9l7 7 7-7',left:'M15 5l-7 7 7 7',right:'M9 5l7 7-7 7',
 undo:'M3 4v6h6M3 10a9 9 0 1 1 2 8',save:'M5 3h12l4 4v13H3V3h2M7 3v6h10V3M8 20v-7h8v7',
 screen:'M2 4h20v13H2zM12 17v4M8 21h8',trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7'
};
function icon(k){return '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[k]+'"/></svg>'}
document.querySelectorAll('[data-i]').forEach(e=>e.innerHTML=icon(e.dataset.i));

const palettes={heat:['随温度变化','linear-gradient(108deg,#40e9ae,#dce676,#ffb553,#ff525e)'],mint:['薄荷绿','#56edc0'],ice:['冰蓝 / 淡紫','linear-gradient(110deg,#77daff 48%,#958aff 50%)'],mono:['月白','#f7f9fd'],coral:['蜜桃 / 珊瑚','linear-gradient(110deg,#ffaf72 48%,#ff7186 50%)']};
let state,draft,token,selected,rot=false,pending=0,serial=0,drag,notifyTimer,lastFace='',lastId='',rowsKey='',lastState='';
const equal=(a,b)=>Object.keys(a).every(k=>a[k]===b[k]);
function notify(text){clearTimeout(notifyTimer);$('toast').textContent=text;$('toast').hidden=false;notifyTimer=setTimeout(()=>$('toast').hidden=true,2800)}
function modal(title,html,action,label='知道了'){
 $('cancelExit').hidden=action!==exitProgram;
 $('modalTitle').textContent=title;$('content').innerHTML=html;$('ok').textContent=label;$('ok').disabled=false;
 $('ok').onclick=async()=>{if(!action)return $('modal').close();$('ok').disabled=true;
 try{await action()}catch(e){$('modal').close();notify(e.message)}finally{$('ok').disabled=false}};
 $('modal').showModal();
}
$('close').onclick=()=>$('modal').close();
$('cancelExit').onclick=$('close').onclick;
$('exit').onclick=()=>modal('退出 FlowScreen？','<p>退出后，控制台和水冷屏刷新都会停止。已保存的设置和登录自启保持不变。</p><p>只想收起控制台，直接关闭浏览器标签页即可。</p>',exitProgram,'确认退出');
let exiting=false;
async function exitProgram(){
 if(pending)throw Error('正在保存设置，请稍后再试');
 if(hasDrafts())throw Error('请先保存或取消标记为草稿的页面');
 exiting=true;serial++;
 try{
  const response=await fetch('/api/control',{method:'POST',headers:{'Content-Type':'application/json','X-Flow':token},body:JSON.stringify({action:'exit'})});
  if(!response.ok||!(await response.json()).exiting)throw Error();
 }catch{
  exiting=false;throw Error('未能确认退出，请刷新页面或从托盘退出');
 }
 clearInterval(poll);
 $('modal').close();$('glass').pause();
 for(const el of document.querySelectorAll('header,main,#alert,#toast'))el.hidden=true;
 $('stopped').hidden=false;
 for(let i=0;i<20;i++){
  await new Promise(resolve=>setTimeout(resolve,400));
  try{
   const r=await fetch('/api/state',{cache:'no-store',signal:AbortSignal.timeout(1500)});
   if(r.ok&&(await r.json()).token===token)continue;
  }catch{}
  $('stopped').querySelector('h2').textContent='FlowScreen 已退出';
  $('stopped').querySelector('p').textContent='可以关闭此标签页。双击控制台快捷方式或 FlowScreen.exe 即可重新启动。';
  return;
 }
 $('stopped').querySelector('h2').textContent='程序仍在运行';
 $('stopped').querySelector('p').textContent='请刷新页面重试，或右键托盘图标退出。';
}
$('help').onclick=()=>modal('使用说明','<p><b>点选即切换</b><br>点页面名称即可切到水冷屏。勾选框只控制页面是否加入右 Ctrl + ← / → 轮换。轮换中可以拖动排序。</p><p><b>编辑布局</b><br>拖动图层调整位置，滚轮调整大小。编辑时实屏同步预览，切页后回来可继续。保存只更新当前页，取消恢复编辑前的布局。关闭控制台会放弃未保存的草稿。</p><p><b>布局模板</b><br>素材页可套用模板，也可将当前设计保存为模板。模板单独保存，不受取消编辑影响。恢复默认布局后可撤销。</p><p><b>音乐律动</b><br>自动切页开启后会跟随音乐，暂停 4 秒后返回。手动切页优先。频谱来自系统输出，不使用麦克风。</p><b>AI 多任务</b><br>按任务数量分别设置内容、时钟和提醒。绿点表示实屏当前布局。选择数字或预览状态只会更换网页示例，改动会自动保存，并在实屏满足对应任务数量时生效。待处理任务计入总数。点「返回实屏」继续跟随。</p><p><b>实时显示</b><br>保持独立程序和快捷键助手运行即可关闭网页。硬件数据来自 FlowScreen 自带的 LibreHardwareMonitor 采集服务。点「自由布局」→「添加传感器」多选指标，拖动摆放。可在托盘菜单「硬件传感器」安装或卸载服务。AI 额度取自最近一次本机记录。</p>');
function btn(label,cls,html,click){let b=document.createElement('button');b.title=label;b.setAttribute('aria-label',label);b.className=cls;b.innerHTML=html;b.onclick=click;return b}
function addFieldReset(row,key,label,reset){
 const wrap=document.createElement('div');
 wrap.className='resetField';
 const b=btn('重置'+label,'resetOne',icon('undo'),reset);
 b.type='button';b.dataset.reset=key;
 row.replaceWith(wrap);wrap.append(row,b);
}
function initFieldResets(){
 for(const [key,name] of Object.entries({clock:'时间字体',size:'时间大小',ink:'时间颜色',temp:'温度字体',scale:'温度大小',digits:'数字颜色',dial:'指示器',palette:'配色'})){
  const row=key==='dial'?$('dial').previousElementSibling:key==='palette'?$('scheme').parentElement:$(key).closest('.field');
  addFieldReset(row,key,name,()=>edit({[key]:state.presets[selected][key]}));
 }
 for(const [key,[id]] of Object.entries({...wallRanges,size:['wSize'],ink:['wInk']})){
  const row=$(id).closest('.field');
  addFieldReset(row,id,row.firstChild.textContent,()=>editWall({[key]:wallDefaults[key]}));
 }
 for(const [key,name] of Object.entries(wallWidgets))
  addFieldReset($('pos-'+key).closest('.field'),'pos-'+key,name+'位置',()=>positionWall(key,wallDefaults[key]));
 addFieldReset($('lyricPriority').closest('.field'),'lyricPriority','歌词优先顺序',()=>post({action:'lyricPriority',priority:'auto'}));
}
function choice(k,v,label,html,color){
 const b=btn(label,'',html,()=>edit({[k]:v}));b.dataset.val=v;
 if(color)b.style.setProperty('--color',color);$(k).append(b)
}
for(const k of ['clock','temp']){
 for(const [id,label] of Object.entries({wide:'Flow Wide',electro:'Electrolize',segment:'Segment'}))$(k).add(new Option(label,id));
 $(k).onchange=()=>edit({[k]:$(k).value})
}
$('digits').onchange=()=>edit({digits:$('digits').value});
for(const [v,t] of [[90,'小'],[100,'中'],[110,'大']])choice('scale',v,t,t);
for(const [v,t] of [[84,'小'],[92,'中'],[100,'大']])choice('size',v,t,t);
for(const [v,[label,c]] of Object.entries({white:['纯白','#fff'],ice:['冰蓝','#b7e4ff'],mint:['薄荷','#acf4de']}))choice('ink',v,label,'',c);
for(const [v,[label,c]] of Object.entries(palettes))choice('palette',v,label,'',c);
function gauge(k){
 let art='';
 if(k==='ring')art='<circle cx="20" cy="20" r="15" stroke="#d6dbea"/><circle cx="20" cy="20" r="15" transform="rotate(-90 20 20)" stroke-dasharray="62 100" stroke-linecap="round"/>';
 if(k==='tick')for(let i=0;i<24;i++)art+='<path d="M20 3v6" transform="rotate('+i*15+' 20 20)" stroke-width="2.4" stroke="'+(i<16?'currentColor':'#d6dbea')+'"/>';
 if(k==='bar')art='<path stroke-linecap="round" stroke-width="5" stroke="#d6dbea" d="M3 20h34"/><path stroke-linecap="round" stroke-width="5" d="M3 20h21"/>';
 if(k==='steps')for(let i=0;i<9;i++)art+='<path d="M'+(4+i*4)+' 14v12" stroke-width="2.7" stroke="'+(i<6?'currentColor':'#d6dbea')+'"/>';
 return '<svg viewBox="0 0 40 40" fill="none" stroke="currentColor" stroke-width="3.7">'+art+'</svg>'
}
for(const [id,name] of Object.entries({ring:'圆环',tick:'刻度环',bar:'横向条',steps:'分段条'}))choice('dial',id,name,gauge(id)+name);
function edit(patch){
 if(!state||!selected)return;
 const id=selected,style={...draft,...patch};
 if(equal(style,draft))return;
 state.styles[id]=style;draft=style;
 post({action:'appearance',id,style});
}
// Layout selection and sample events stay inside the tab. Only settings persist.
const sceneNames=['空闲','1 项','2 项','3 项','4 项','5 项','6 项','7 项及以上'];
const statusNames={normal:'正常运行',empty:'暂无任务',mixed:'多条未读',answer:'等你回答',confirm:'等你确认',approval:'等待审批',done:'未读回答',failed:'任务失败',stopped:'任务中断',start:'刚刚启动',stale:'等待更新',noquota:'暂无额度'};
let scenePin=null, demoEvent='', demoPage=0, sceneTab=0, fieldKey='', lastN=-1;
let lastLiveN=1;
const sceneNum=()=>scenePin??Math.min(state.taskCount??lastLiveN,7);
function pickScene(n,event=''){
 scenePin=n;demoPage=0;demoEvent=event;lastId='';render()
}
function changeScene(patch){
 const scene=String(sceneNum());
 const value={...state.scenes[scene],...patch};
 if(equal(value,state.scenes[scene]))return;
 state.scenes[scene]=value;
 post({action:'scene',scene,value});
}
sceneNames.forEach((s,n)=>{
 const b=btn(s,'',n===7?'7 项+':s,()=>pickScene(n));
 $('sceneGrid').append(b)
});

$('backToLive').onclick=()=>pickScene(null);
$('sceneEvent').onchange=e=>e.target.value==='live'?pickScene(null):pickScene(sceneNum(),e.target.value);
[...$('sceneTabs').children].forEach((b,i)=>b.onclick=()=>{sceneTab=i;render()});
[...$('samplePage').children].forEach((b,i)=>b.onclick=()=>{scenePin=7;demoPage=i;render()});
$('sceneCopy').onchange=()=>{
 const from=$('sceneCopy').value;$('sceneCopy').value='';
 if(from==='page'){
  const {clock,ink,size}=state.styles.multi;changeScene({clock,ink,size})
 }else if(from!==''){
  const src=state.scenes[from],n=sceneNum();
  const delta={...src};
  if(n!==Number(from)){delete delta.recent;delete delta.period;}
  if(n===1&&Number(from)!==1&&delta.notes)delta.notes=3;
  changeScene(delta);
 }
};
$('sceneReset').onclick=()=>changeScene(state.sceneDefault);
function sceneFields(n){
 const parent=$('sceneFields');
 parent.replaceChildren();
 function hint(s){
  const p=document.createElement('p');p.className='sceneHelp';p.textContent=s;parent.append(p)
 }
 function field(name,k){
  const div=document.createElement('div');div.className='field';
  const title=document.createElement('span');title.textContent=name;div.append(title);parent.append(div);
  addFieldReset(div,'scene-'+k,name,()=>changeScene({[k]:state.sceneDefault[k]}));
  return div
 }
 function toggle(k,name,yes=true){
  const b=btn(name,'toggle','<span></span>',()=>changeScene({[k]:state.scenes[sceneNum()][k]? (yes===true?false:0):yes}));
  b.setAttribute('role','switch');b.dataset.toggle=k;field(name,k).append(b)
 }
 function options(k,name,values,seg=false){
  const row=field(name,k);
  if(seg){
   const group=document.createElement('div');group.className='segments';
   for(const [value,label] of values){
    const b=btn(name+' '+label,'',label,()=>changeScene({[k]:value}));
    b.dataset.key=k;b.dataset.setting=String(value);group.append(b);
   }
   row.append(group);
  }else{
   const select=document.createElement('select');
   select.setAttribute('aria-label',name);select.dataset.key=k;
   for(const [v,t] of values)select.add(new Option(t,v));
   select.onchange=()=>changeScene({[k]:typeof values[0][0]==='number'?Number(select.value):select.value});
   row.append(select)
  }
 }
 if(sceneTab===0){
  if(!n)options('recent','每页未读结果',[[0,'不显示'],[1,'每页 1 条'],[2,'每页 2 条'],[3,'每页 3 条']]);
  else if(n===1)options('notes','进展记录',[[0,'只显示状态'],[1,'最新 1 条'],[2,'最近 2 条'],[3,'最近 3 条']]);
  else toggle('notes','最新进展',3);
  toggle('tokens','本轮 Token');
  if(n)toggle('duration','任务时长');
  toggle('quota','本周剩余额度');
  options('period',n===7?'自动翻页':(n?'提醒轮播':'未读翻页'),[[5,'每 5 秒'],[8,'每 8 秒'],[12,'每 12 秒'],[20,'每 20 秒']]);
  hint(!n?'每页条数越少，能看到的回答越长。未读结果超出一页时自动翻页。':n===7?'每页最多 6 项，待处理任务优先。示例用 8 项任务演示翻页。':'进展摘自对话中的公开说明。Token 含缓存输入和输出，K 表示千，M 表示百万。');
 }else if(sceneTab===1){
  options('clock','时间字体',[['wide','Flow Wide'],['electro','Electrolize'],['segment','Segment']]);
  options('size','时间大小',[[84,'小'],[92,'中'],[100,'大']],true);
  options('ink','时间颜色',[['white','纯白'],['ice','冰蓝'],['mint','薄荷']],true);
  hint('时钟随任务数量自动切换。修改这里的外观只影响所选布局。');
 }else{
  if(n)options('accent','待处理颜色',[['amber','琥珀'],['rose','珊瑚'],['sky','天蓝']],true);
  if(n)options('banner','失败和中断提示',[[0,'关闭'],[15,'15 秒'],[30,'30 秒'],[60,'60 秒'],[90,'90 秒']]);
  toggle('done','未读回答摘要');toggle('failed','任务失败');toggle('stopped','任务中断');
  hint(n?'回答摘要在顶部轮播，直到 Codex 标记已读。提问和审批仍优先显示。':'摘要摘自最终回答。Codex 标为已读后，对应结果自动隐藏。')
 }
}
function sceneUI(){
 if(state.taskCount!=null)lastLiveN=state.taskCount;
 const n=sceneNum(),opts=state.scenes[n],live=state.taskCount;
 const sample=scenePin!==null;
 const key=n+'-'+sceneTab;
 if(lastN!==n){
  lastN=n;
  const events=n?['normal','answer','confirm','approval','done','failed','stopped','start','stale','noquota']:['empty','mixed','done','failed','stopped','noquota'];
  $('sceneEvent').replaceChildren(new Option('跟随实屏','live'),...events.map(e=>new Option(statusNames[e],e)));
  $('sceneCopy').replaceChildren(new Option('从本页其他场景复制…',''),...sceneNames.flatMap((s,i)=>i===n?[]:[new Option(s,i)]),new Option('恢复原页面时钟','page'));
 }
 if(fieldKey!==key){fieldKey=key;sceneFields(n)}
 $('sceneEvent').value=sample?demoEvent||(n?'normal':'mixed'):'live';
 $('follow').textContent=live==null?'实屏未同步':'实屏 · '+(live?live+' 项':'空闲');
 $('follow').classList.toggle('online',live!=null);
 $('pagesDemo').hidden=n!==7;
 $('sceneReset').disabled=equal(opts,state.sceneDefault);
 $('sceneScope').textContent='只修改「'+sceneNames[n]+'」布局 · 自动保存';
 for(const [id,v] of [['sceneGrid',n],['samplePage',demoPage],['sceneTabs',sceneTab]]){
  [...$(id).children].forEach((b,i)=>{
   b.setAttribute('aria-pressed',v===i);
   if(id==='sceneGrid')b.classList.toggle('now',live!=null&&Math.min(live,7)===i)
  })
 }
 for(const b of $('sceneFields').querySelectorAll('[data-toggle]'))b.setAttribute('aria-checked',!!opts[b.dataset.toggle]);
 for(const el of $('sceneFields').querySelectorAll('[data-key]')){
  const v=String(opts[el.dataset.key]);
  if(el.tagName==='SELECT')el.value=v;else el.setAttribute('aria-pressed',v===el.dataset.setting)
 }
}
function showDemo(){
 const n=sceneNum(),event=$('sceneEvent').value;
 const opts=state.scenes[n];
 const caption=sceneNames[n]+' · '+statusNames[event];
 $('previewLabel').textContent='场景预览';
 $('title').textContent='AI 多任务';
 $('backToLive').hidden=false;
 $('sync').classList.remove('ok');
 $('sync').textContent=caption+' · 示例';
 $('hint').textContent=pending?'正在保存设置…':'示例仅在网页显示，设置按真实任务数自动生效';
 if(['done','failed','stopped'].includes(event)&&(!opts[event]||!(n?(event==='done'||opts.banner):opts.recent)))$('hint').textContent='此布局已关闭相应提醒，示例不会显示该提示';
 const url='/multi.png?'+new URLSearchParams({n:n===7?8:n,event,page:demoPage,v:state.generation});
 if(lastId!==url){lastId=url;$('multiFrame').hidden=false;$('multiFrame').src=url}
}


function styles(){
 const multi=selected==='multi';
 const movie=!!state.videos?.[selected];
 if(layoutView())return;
 for(const el of document.querySelectorAll('[data-temperature]'))el.hidden=multi||movie;
 document.body.dataset.page=selected;
 $('scenes').hidden=!multi;$('classic').hidden=multi||movie;
 wallView(movie);
 if(!multi || scenePin===null){$('previewLabel').textContent='屏幕预览';$('backToLive').hidden=true;}
 if(multi)sceneUI();else{scenePin=null;demoEvent='';demoPage=0}
 $('face').hidden=multi||movie;
 $('multiFrame').hidden=!multi;
 if(multi||movie){
  $('strip').hidden=true;
  $('glass').pause();$('glass').hidden=true;
 }
 if(movie)return;
 for(const k of ['temp','clock','digits'])$(k).value=draft[k];
 for(const k of ['ink','dial','size','scale','palette'])for(const b of $(k).children)b.setAttribute('aria-pressed',b.dataset.val===String(draft[k]));
 $('scheme').textContent=palettes[draft.palette][0];
 const face='/face?'+new URLSearchParams({...draft,v:[Math.floor(Date.now()/60000),...(state.temps||[])]});
 if(!multi&&face!==lastFace){lastFace=face;$('face').src=face}
 $('scope').textContent='只修改「'+state.pages[selected]+'」 · 自动保存';
 $('reset').disabled=equal(draft,state.presets[selected]);
}
$('reset').onclick=()=>edit(state.presets[selected]);
$('copy').onchange=()=>{
 const from=$('copy').value;$('copy').value='';
 if(state.aspect?.[selected]&&state.aspect?.[from]&&state.styles[from])edit(state.styles[from])
};
function playlist(order,first=state.first){
 if(!order.length){notify('轮换列表至少保留一页');return}
 return post({action:'playlist',order,first},'轮换设置已保存')
}
function move(k,to){const list=state.order.filter(x=>x!==k);list.splice(to,0,k);playlist(list)}
function choose(k){if(k===selected)return;selected=k;draft=state.styles[k];post({action:'show',id:k})}
function rows(){
 const list=rot?state.order:Object.keys(state.pages);
 const key=JSON.stringify([rot,state.pages,state.loops,state.mode,state.order,state.first,state.layoutEditors,state.online,state.generation===state.ack,selected]);
 if(key!==rowsKey){
 rowsKey=key;
 const images=Object.keys(state.aspect||{}).filter(k=>k!==selected);
 $('copy').closest('label').hidden=!state.aspect?.[selected];
 $('copy').disabled=!images.length;
 $('copy').replaceChildren(new Option(images.length?'从其他图片复制…':'暂无其他图片',''),...images.map(k=>new Option(state.pages[k],k)));
 $('all').innerHTML='全部 <small>'+Object.keys(state.pages).length+'</small>';$('rotation').innerHTML='轮换中 <small>'+state.order.length+'</small>';
 $('all').setAttribute('aria-pressed',!rot);$('rotation').setAttribute('aria-pressed',rot);
 $('listTip').textContent=rot?'拖动或点击箭头调整切换顺序':'勾选页面，加入快捷键轮换';
 const old=$('rows').scrollTop;$('rows').replaceChildren();
 list.forEach((k,i)=>{
  const name=state.pages[k],on=state.order.includes(k),r=document.createElement('div');r.className='row';r.dataset.id=k;
  if(rot){
   r.draggable=true;r.innerHTML='<span class="index">'+String(i+1).padStart(2,'0')+'</span>';
   r.ondragstart=e=>{drag=k;e.dataTransfer.setData('text/plain',k)};
   r.ondragover=e=>{if(drag){e.preventDefault();r.classList.add('over')}};r.ondragleave=()=>r.classList.remove('over');
   r.ondrop=e=>{e.preventDefault();r.classList.remove('over');if(drag&&drag!==k)move(drag,i);drag=null};r.ondragend=()=>{drag=null;r.classList.remove('over')};
  }
  const item=btn('显示'+name,'choose','<img alt="" class="thumb"><span class="name"></span>',()=>choose(k));
  item.classList.toggle('hasDraft',!!state.layoutEditors?.[k]);
  item.firstChild.src=(state.videos?.[k]?'/wall/thumb?id=':'/strip?id=')+encodeURIComponent(k);item.lastChild.textContent=name;
  if(state.mode===k&&['Flow480','simulator'].includes(state.online)&&state.generation===state.ack)item.insertAdjacentHTML('beforeend','<span class="live" title="当前显示"></span>');
  r.append(item);
  if(rot){
   for(const d of [-1,1]){const a=btn((d<0?'上移':'下移')+name,'icon',icon(d<0?'up':'down'),()=>move(k,i+d));a.disabled=i+d<0||i+d>=list.length;r.append(a)}
  }else{
   if(state.videos?.[k]&&!on&&k!==state.mode)r.append(btn('移除'+name,'icon',icon('trash'),()=>modal('移除视频页面',isScene(k)?'<p>移除此页、组件设置和本地生成的循环视频，保留 Steam 场景订阅。</p>':isLocal(k)?'<p>只移除此页和本地引用，保留原视频。</p>':'<p>只移除本页和组件设置，保留 Steam 订阅和原视频。</p>',()=>{$('modal').close();post({action:'remove',id:k},'已移出页面库')},'移除')));
   if(k.startsWith('u')&&!on&&k!==state.mode)r.append(btn('移除'+name,'icon',icon('trash'),()=>modal('移除图片','<p>将从页面库移除此素材，本机原图保留。</p>',()=>{$('modal').close();post({action:'remove',id:k},'已移出页面库')},'移除')));
   const add=btn((on?'移出轮换 · ':'加入轮换 · ')+name,'check',on?icon('check'):'',()=>playlist(on?state.order.filter(x=>x!==k):[...state.order,k]));
   add.setAttribute('aria-pressed',on);r.append(add)
  }
  $('rows').append(r);
 });
 $('rows').scrollTop=old;
 $('first').replaceChildren(...state.order.map(k=>new Option(state.pages[k],k)),new Option('上次显示','last'));
 }
 $('first').value=state.first;
 for(const r of $('rows').children){r.classList.toggle('selected',r.dataset.id===selected);r.querySelector('.choose').setAttribute('aria-pressed',r.dataset.id===selected)}
 $('dots').innerHTML=list.length<=10?list.map(k=>'<span class="'+(k===selected?'on':'')+'"></span>').join(''):'';
 for(const id of ['prev','next'])$(id).disabled=list.length<2&&list.includes(selected);
}
$('first').onchange=()=>playlist(state.order,$('first').value);
$('all').onclick=()=>{rot=false;render()};$('rotation').onclick=()=>{rot=true;render()};
function turn(d){const list=rot?state.order:Object.keys(state.pages),i=list.indexOf(selected);choose(list[i<0?(d>0?0:list.length-1):(i+d+list.length)%list.length])}
$('prev').onclick=()=>turn(-1);$('next').onclick=()=>turn(1);

$('import').onclick=()=>{
 let movie=false,added='';
 modal('导入本地素材',`<div class="segments" id="importType"><button aria-pressed="true">图片</button><button id="importVideo" aria-pressed="false">视频</button></div>
 <div id="imageChoice"><input type="file" id="file" hidden accept="image/jpeg,image/png,image/webp">
 <button type="button" id="imageDrop" aria-label="选择或更换图片">
 <span class="dropEmpty"><svg aria-hidden="true" viewBox="0 0 40 40" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="8" width="28" height="25" rx="5"/><path d="M6 28l8-8 6 6 4-4 9 8"/><circle cx="23" cy="16" r="2.4"/><path d="M33 3v10m-5-5h10" stroke-width="6" stroke="#f5f6ff"/><path d="M33 3v10m-5-5h10"/></svg>
 <strong>点击选择图片<span> 或拖放到这里</span></strong><small>JPG、PNG、WebP · 最大 8 MB</small></span>
 <img id="uploadPic" hidden alt="导入预览"><span class="replaceImage">更换图片</span>
 </button><label class="field">页面名称<input id="filename" maxlength="16" placeholder="如 夜色"></label><p class="note" id="filetip" role="status">默认居中铺满，不叠加组件，可随时缩小至完整显示。</p></div>
 <div id="videoChoice" hidden><p>全屏静音循环，可拖动取景、滚轮缩放并添加小组件。</p><p class="note">MP4 / M4V / MOV / MKV / AVI / WMV / WebM<br>实际支持取决于 Windows 解码器，推荐 H.264 MP4。</p>
 <p id="pickTip" role="status">选择文件后直接加入页面库，保留原视频位置，无需复制。添加不会切换实屏。</p></div>`,async()=>{
   if(movie){
    if(added){$('modal').close();$('wallDialog').close();rot=false;choose(added);render();return}
    const tip=$('pickTip');
    tip.textContent='请在 Windows 窗口选择视频，随后会检查能否播放。';
    for(const b of $('importType').children)b.disabled=true;
    // The OS dialog may stay open while the user continues editing other pages.
    let res,problem;
    try{
     const r=await fetch('/api/control',{method:'POST',headers:{'Content-Type':'application/json','X-Flow':token},body:JSON.stringify({action:'pickVideo'})});
     const data=await r.json();
     if(!r.ok)throw Error(data.error||'无法导入，请重试。');
     res=data;
     if(res.result&&!pending)await refresh();
    }catch(e){problem=e.message}
    if(tip!==$('pickTip')||!$('modal').open)return;
    if(!res?.result){
     tip.textContent=res?'已取消选择，可以重新选择视频。':problem||'无法导入，请重试。';
     for(const b of $('importType').children)b.disabled=false;
     return
    }
    added=res.result;if($('wallDialog').open)scanWall(added);tip.textContent='已加入页面库 · '+res.pages[added];
    $('ok').textContent='切换到此页';return
   }
   const title=$('filename').value.trim();if(!title){$('filename').focus();return}
   const res=await post({action:'upload',data:$('uploadPic').src.split(',')[1],title});
   $('modal').close();if(res){if($('wallDialog').open)scanWall(res.result);notify('已导入，勾选即可加入轮换')}
 },'加入页面库');
 for(const b of $('importType').children)b.onclick=()=>{
  movie=b.id==='importVideo';
  for(const item of $('importType').children)item.setAttribute('aria-pressed',item===b);
  $('imageChoice').hidden=movie;$('videoChoice').hidden=!movie;
  $('ok').textContent=movie?'选择视频并加入':'加入页面库';
  $('ok').disabled=!movie&&$('uploadPic').hidden
 };
 $('ok').disabled=true;
 const file=$('file'),drop=$('imageDrop'),pic=$('uploadPic'),tip=$('filetip');
 let version=0;
 function loadImage(f){
  if(!f)return;
  const request=++version;
  $('ok').disabled=!movie;pic.hidden=true;pic.removeAttribute('src');drop.classList.remove('ready');
  $('filename').value='';
  const fail=message=>{if(request===version&&tip===$('filetip')){tip.textContent=message;tip.classList.add('invalid')}};
  tip.classList.remove('invalid');
  if(f.size>8388608||!['image/png','image/jpeg','image/webp'].includes(f.type))return fail('请选择 8 MB 以内的 JPG、PNG 或 WebP 图片');
  tip.textContent='正在读取图片…';
  const reader=new FileReader();
  reader.onerror=()=>fail('无法读取文件，请重新选择图片');
  reader.onload=async()=>{
   if(file!==$('file')||request!==version)return;
   const image=new Image();image.src=reader.result;
   try{await image.decode()}catch{return fail('无法读取图片，请检查文件格式')}
   if(file!==$('file')||request!==version)return;
   if(image.naturalWidth*image.naturalHeight>24000000)return fail('图片超过 2400 万像素，请先缩小后再导入');
   pic.src=reader.result;pic.hidden=false;drop.classList.add('ready');
   $('filename').value=f.name.replace(/\.[^.]+$/,'').slice(0,16);$('ok').disabled=false;
   tip.textContent=image.naturalWidth+' × '+image.naturalHeight+'  ·  保留完整原图，可随时重新取景'
  };
  reader.readAsDataURL(f)
 }
 drop.onclick=()=>file.click();
 file.onchange=()=>{const f=file.files[0];file.value='';loadImage(f)};
 drop.ondragover=e=>{e.preventDefault();e.dataTransfer.dropEffect='copy';drop.classList.add('dragging')};
 drop.ondragleave=()=>drop.classList.remove('dragging');
 drop.ondrop=e=>{e.preventDefault();drop.classList.remove('dragging');loadImage(e.dataTransfer.files[0])};
};
function video(){
 const v=$('glass');if(selected==='glass'&&!inLayout()&&!document.hidden&&!v.error){
  v.hidden=false;if(v.paused)v.play().catch(()=>{v.hidden=true})
 }else{v.pause();v.hidden=true}
}
$('musicAuto').onchange=e=>post({action:'musicAuto',enabled:e.target.checked},e.target.checked?'音乐自动切页已开启':'音乐自动切页已关闭');
function render(){
 if(!state)return;
 $('musicAuto').checked=!!state.musicAuto;
 $('musicAuto').disabled=!!pending;
 $('musicHint').textContent=state.musicActive?'已自动切入 · 关闭开关可立即返回':'暂停或停止 4 秒后返回，手动切页优先。';
 rows();styles();
 const frame=selected==='multi'?$('multiFrame'):$('strip');
 const direct=['Flow480','simulator'].includes(state.online),synced=direct&&state.generation===state.ack&&state.mode===selected&&!pending;
 const output=state.panel, label=document.querySelector('.resolution');
 const transport=output?output.driver:'USB 直连';
 label.textContent=output?output.width+' × '+output.height:'480 × 480';
 label.title=output?output.model+' · '+transport+' · 旋转 '+output.rotation+'°'+(output.width!==output.height?' · 实屏自动重排，编辑区为方形基准画布':''):'编辑画布';
 $('status').title=label.title;
 $('title').textContent=state.pages[selected];
 if(inLayout()&&selected==='multi'&&!editing()&&scenePin!==null)return;
 if(inLayout()||state.videos?.[selected]){
  $('status').classList.toggle('on',synced);
  $('status').textContent=state.sleeping?'实屏已熄屏':direct?(state.online==='simulator'?'本机预览':transport)+(editing()?' · 实时预览':inLayout()?'':' · 全屏视频'):'实屏未连接';
  $('sync').classList.toggle('ok',synced);
  $('sync').textContent=pending?(editing()?'正在同步…':'正在保存…'):state.sleeping?'亮屏后恢复播放':synced?(state.online==='simulator'?'本机预览已更新':'已发送到水冷屏'):'等待画面…';
  $('hint').textContent=(isLocal(selected)?'本地视频':'Wallpaper Engine')+' · 拖动取景 · 滚轮缩放';
  if(inLayout())$('hint').textContent=layoutHint();
  if(editing()&&!pending&&!state.sleeping&&synced)$('sync').textContent='实时预览 · 尚未保存';
  if(inLayout()&&layoutSpec().layers.spectrum?.on&&state.audioUnavailable)$('hint').textContent='无法读取默认音频输出，正在重试…';
  const cache=state.videoCache;
  if(cache)$('hint').textContent+=' · 视频缓存共 '+(cache.used/1048576).toFixed(1)+' / '+cache.limit/1048576+' MiB';
  lastId='';return
 }
 if(selected==='multi' && scenePin!==null){
  $('status').classList.toggle('on',direct&&!state.error);
  $('status').textContent=state.sleeping?'Flow480 · 已熄屏':direct?(state.online==='simulator'?'本机预览 · ':transport+' · ')+state.pages[state.mode]:'独立程序未连接';
  showDemo();return
 }
 if(state.sleeping){
  $('status').classList.remove('on');$('status').textContent='Flow480 · 已熄屏';
  $('sync').classList.remove('ok');$('sync').textContent=pending?'正在保存…':'亮屏后自动更新';
  $('hint').textContent='水冷屏已暂停刷新，当前为示例预览';
  $('glass').pause();$('glass').hidden=true;
  const sleepId='sleep-'+selected+(selected==='multi'?state.generation:'');if(lastId!==sleepId){lastId=sleepId;frame.hidden=false;frame.src=selected==='multi'?'/multi.png':'/strip?id='+encodeURIComponent(selected)}
  return
 }
 $('status').classList.toggle('on',direct&&!state.error);
 $('status').textContent=direct?(state.online==='simulator'?'本机预览 · ':transport+' · ')+state.pages[state.mode]:'独立程序未连接';
 $('sync').classList.toggle('ok',synced);
 $('sync').innerHTML=icon(synced?'check':'screen')+(pending?'正在保存…':synced?(state.online==='simulator'?'本机预览已更新':'已发送到水冷屏'):direct?'已保存，等待发送…':'已保存到本机');
 $('hint').textContent=direct?'点击页面即可切换，外观随页面一起变化':'当前为示例预览，独立版连接后生效';
 if(selected==='multi'&&synced&&!state.demo)$('hint').textContent='任务自动排版 · 周额度取自最近一次本机记录';
 if(state.online==='simulator')$('hint').textContent='本机预览 · 未连接 USB'+(state.demo?' · AI 使用示例数据':'');
 if(state.standalone)$('hint').textContent+=(state.online==='simulator'?'。右键托盘里的 FlowScreen 图标可连接实屏、设置 Codex 或退出。':' 右键托盘图标可切回预览或退出。');
 if(state.demo&&selected==='multi')$('hint').textContent='AI 示例数据 · 未启用本地对话读取';
 const live=synced&&selected!=='glass';
 if(direct&&!synced&&selected!=='glass'){
  if(!lastId.startsWith(selected+'&')){
   frame.hidden=true;lastId='';video()
  }
  return
 }
 const id=selected+(live?'&generation='+state.generation+'&v='+state.stamp:selected==='multi'?'&v='+state.generation:'');
 if(lastId!==id&&(!pending||!lastId.startsWith(selected+'&'))){
  lastId=id;frame.hidden=false;frame.src=selected==='multi'?'/multi.png?id='+id:'/strip?id='+id;video()
 }
 if(selected==='glass'&&!$('glass').paused&&!$('glass').error)$('strip').hidden=true;
}
$('glass').onplaying=()=>{if(selected==='glass')$('strip').hidden=true};
$('glass').onerror=()=>{$('strip').hidden=false;$('glass').hidden=true};
function warning(msg){$('alert').textContent=msg;$('alert').hidden=!msg}
$('popDisplay').onclick=()=>window.open('/display','FlowScreenDisplay','popup,width=670,height=600');
function update(res){
 // Reload only our local control panel after an asset update, never while editing.
 if(res.uiRev && document.documentElement.dataset.build!==res.uiRev && !pending && !hasDrafts() && !$('modal').open){
  location.reload();return
 }
 lastState=JSON.stringify(res);
 if(res.token)token=res.token;
 state=res;selected=res.mode;draft=state.styles[selected];
 $('exit').hidden=!state.standalone;
 warning(state.error||(!state.temps&&!state.sleeping?'独立程序未连接，外观会保存在本机。':''));
 render()
}
let queue=Promise.resolve();
function post(body,toast,onError){
 pending++;serial++;render();
 async function send(){
  let res;
  try{
   const r=await fetch('/api/control',{method:'POST',headers:{'Content-Type':'application/json','X-Flow':token},body:JSON.stringify(body),keepalive:['appearance','saveLayout','cancelLayout'].includes(body.action)});
   const data=await r.json();if(!r.ok)throw Error(data.error||'连接已更新，请重试');
   res=data;if(toast)notify(toast);return res
  }catch(e){if(onError)onError(e.message);else notify(e.message)}
  finally{
   pending--;
   if(!pending){
    if(res){update(res);setTimeout(refresh,160)}
    else{lastState='';refresh()}
   }
  }
 }
 queue=queue.then(send,send);return queue;
}
async function refresh(){
 if(exiting||pending||document.hidden)return;
 const id=++serial;
 try{
  const r=await fetch('/api/state');if(!r.ok)throw Error();const obj=await r.json();
  if(id===serial){if(JSON.stringify(obj)===lastState){styles();return}update(obj)}
 }catch{if(id===serial){lastState='';warning('快捷键助手未连接，正在重连…');$('status').classList.remove('on');$('status').textContent='连接中…';$('sync').textContent='连接中…'}}
}
document.addEventListener('visibilitychange',()=>{if(!exiting){video();refresh()}});
initLayout();
initWall();
initFieldResets();
refresh();const poll=setInterval(refresh,650);

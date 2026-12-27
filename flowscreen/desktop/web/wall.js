'use strict';
const wallDefaults={x:50,y:50,zoom:100,shade:60,clock:1,cpu:6,gpu:8,size:100,ink:'white'};
const wallSlots=['左上','顶部居中','右上','左侧居中','正中','右侧居中','左下','底部居中','右下'];
const wallWidgets={clock:'时间',cpu:'CPU 温度',gpu:'GPU 温度'};
const wallRanges={zoom:['wZoom','wRatio'],x:['wX','wLeft'],y:['wY','wTop'],shade:['wShade','wPercent']};
let wallRows=[],wallChoice=null,wallRequest=0,wallDrag=null,wallLast=0;
let previousJob='',addingWall=false;
const isScene=id=>id?.startsWith('vs');
const isLocal=id=>id?.startsWith('vl');
const loopRevision=id=>state.loops?.[id]?.revision||'';
function updateLength(){
 const key=wallChoice?.id;if(!isScene(key))return;
 const input=$('loopSeconds'),n=input.valueAsNumber,valid=input.validity.valid,job=state.conversion||{};
 const added=!!state.videos[key],busy=!!job.busy;
 input.disabled=busy;
 for(const btn of $('loopPresets').children){
  btn.disabled=busy;
  btn.setAttribute('aria-pressed',+btn.textContent===n)
 }
 $('loopTip').textContent=!valid?'请输入 5～120 的整数。':busy?'可在后台完成转换。':`预计需要约 ${Math.ceil(n*1.15+3)} 秒 · 可输入 5～120 秒`;
 $('recordAgain').hidden=!added;
 $('recordAgain').disabled=busy||!valid||addingWall;
 $('recordAgain').textContent=busy&&job.id===key?'重新录制中…':valid?`重新录制为 ${n} 秒`:'重新录制';
 if(!added)$('addWall').disabled=busy||!valid||addingWall;
}
const wallStars=new Set();
function wallStream(img,url){
 if(!url){if(img.hasAttribute('src'))img.removeAttribute('src');img.hidden=true;return}
 if(img.getAttribute('src')!==url)img.src=url;
 img.hidden=false;
}
function sampleWall(){
 const show=wallChoice&&$('wallDialog').open&&!document.hidden;
 $('sampleHint').hidden=!!show;
 const stream=show&&isScene(wallChoice.id)&&!state.videos[wallChoice.id]?'/wall/thumb?id=':
  show&&wallChoice.id===state.mode&&!state.sleeping?'/wall/live?id=':'/wall/sample?id=';
 wallStream($('sampleImage'),show?stream+wallChoice.id+(isScene(wallChoice.id)?'&rev='+loopRevision(wallChoice.id):''):null);
}
function wallList(){
 const q=$('wallSearch').value.trim().toLowerCase(),filter=$('wallFilter').value;
 const rows=wallRows.filter(r=>(r.name.toLowerCase().includes(q)||r.id.replace(/^vs?/,'').includes(q))&&
  (filter==='star'?wallStars.has(r.id):filter==='added'?!!state.videos[r.id]:filter==='all'||isScene(r.id)===(filter==='scene')));
 const scenes=wallRows.filter(r=>isScene(r.id)).length;
 $('wallCount').textContent=wallRows.length?'本机有 '+scenes+' 个场景、'+(wallRows.length-scenes)+' 个视频 · 当前显示 '+rows.length+' 个':'没有找到已下载的壁纸，请检查 Steam 库后刷新。';
 const grid=$('wallGrid'),scroll=grid.scrollTop;
 grid.replaceChildren();
 for(const r of rows){
  const card=document.createElement('div');card.className='wallCard';
  const pick=btn('预览 '+r.name,'wallPick','<img loading="lazy" alt=""><span></span>',()=>selectWall(r));
  pick.dataset.id=r.id;pick.setAttribute('aria-pressed',r.id===wallChoice?.id);
  pick.firstChild.src='/wall/thumb?id='+r.id+(isScene(r.id)?'&rev='+loopRevision(r.id):'');
  pick.lastChild.textContent=r.name;
  const star=btn((wallStars.has(r.id)?'取消收藏 ':'收藏 ')+r.name,'star',wallStars.has(r.id)?'★':'☆',()=>{
   if(wallStars.has(r.id))wallStars.delete(r.id);else wallStars.add(r.id);
   try{localStorage.setItem('wall-favourites',JSON.stringify([...wallStars]))}catch{}
   wallList()
  });
  star.setAttribute('aria-pressed',wallStars.has(r.id));card.append(pick,star);
  const flag=document.createElement('small');flag.textContent=(isScene(r.id)?'场景':'视频')+(state.videos[r.id]?' · 已加入':'');card.append(flag);
  grid.append(card);
 }
 grid.scrollTop=scroll;
}
function selectWall(row){
 const changed=wallChoice?.id!==row?.id;
 wallChoice=row;
 $('sampleName').textContent=row?.name||'';
 const scene=isScene(row?.id),job=state.conversion||{};
 const added=!!state.videos[row?.id];
 $('loopControls').hidden=!scene;
 const seconds=state.loops?.[row?.id]?.seconds||5;
 if(scene&&(changed||job.busy&&job.id===row.id||added&&!job.busy))$('loopSeconds').value=job.busy&&job.id===row.id?job.seconds:seconds;
 $('addWall').disabled=!row||addingWall||(!added&&scene&&job.busy);
 $('addWall').textContent=added?'切换到此页':scene?(job.busy&&job.id===row.id?'转换中…':'转换并加入页面库'):'加入页面库';
 $('wallInfo').textContent=!row?'视频直接播放，场景在加入时转为本地循环视频。':scene?
   (added?`当前循环 ${seconds} 秒。重录成功后替换视频，取景与小组件保留。`:'录制时请保持 Wallpaper Engine 运行。生成 1280 × 720 静音循环。'):
   '直接读取本机 MP4，不复制文件。取消订阅或删除源文件后，将无法播放。';
 $('wallAction').textContent=scene&&job.id===row.id&&job.error?job.error:added?'切换后可设置取景和小组件。':
  scene&&job.busy?'可关闭窗口，转换会在后台继续。':'预览和添加都不会切换实屏。';
 for(const b of $('wallGrid').querySelectorAll('.wallPick'))b.setAttribute('aria-pressed',b.dataset.id===row?.id);
 updateLength();sampleWall();
}
function conversionView(){
 const job=state.conversion||{},busy=!!job.busy;
 $('wallSummary').textContent=busy?'转换中':'视频与场景';
 $('wallJob').hidden=!busy;
 if(busy){
  $('jobName').textContent=job.title+' · '+job.seconds+' 秒';
  $('jobStage').textContent=job.stage+(job.progress!=null&&job.progress<100?' · '+job.progress+'%':'');
  if(job.progress==null)$('jobBar').removeAttribute('value');else $('jobBar').value=job.progress;
 }
 const current=busy?job.id:'';
 if(current!==previousJob){
  if(previousJob&&!busy&&job.id)notify(job.error||'场景已保存 · '+job.title);
  previousJob=current;
  if($('wallDialog').open){wallList();selectWall(wallChoice)}
 }
}
async function scanWall(target){
 const id=++wallRequest;
 $('wallGrid').replaceChildren();selectWall(null);
 $('wallCount').textContent='正在读取本机 Steam 订阅…';
 try{
  const r=await fetch('/api/wallpapers',{headers:{'X-Flow':token}});
  if(!r.ok)throw Error();
  const data=await r.json();if(id!==wallRequest)return;
  wallRows=data.videos;wallList();
  const focus=typeof target==='string'?target:state.conversion?.busy?state.conversion.id:null;
  if(focus){
   const row=wallRows.find(r=>r.id===focus);
   if(row){selectWall(row);$('wallGrid').querySelector('[data-id="'+focus+'"]')?.scrollIntoView({block:'nearest'})}
   else $('wallAction').textContent='未找到原订阅，重新录制需要先下载场景。'
  }
 }catch{if(id===wallRequest)$('wallCount').textContent='读取失败，请刷新控制台后重试。'}
}
function editWall(patch,title){
 const options=state.videos[selected];if(!options)return;
 const next={...options,...patch};
 if(equal(next,options)&&!title)return;
 state.videos[selected]=next;
 post({action:'video',id:selected,options:next,title})
}
function positionWall(key,pos){
 const o=state.videos[selected],patch={[key]:pos};
 const occupied=Object.keys(wallWidgets).find(k=>k!==key&&o[k]===pos);
 if(pos>=0&&occupied)patch[occupied]=o[key]>=0?o[key]:wallSlots.findIndex((_,i)=>!Object.keys(wallWidgets).some(k=>o[k]===i));
 editWall(patch);
}
function wallView(movie){
 conversionView();
 $('workshop').disabled=!token;
 $('videoPane').hidden=!movie;
 const show=movie&&state.mode===selected&&!document.hidden&&!state.sleeping&&!exiting&&!$('wallDialog').open;
 const frame=$('wallFrame');
 wallStream(frame,show?'/wall/live?id='+selected:null);
 if(!movie)return;
 $('wallKind').textContent=isScene(selected)?'场景循环':isLocal(selected)?'本地视频':'全屏视频';
 $('editLength').hidden=!isScene(selected);
 if(isScene(selected))$('editLength').textContent='当前循环 '+(state.loops?.[selected]?.seconds||5)+' 秒 · 调整时长';
 const o=state.videos[selected];
 if(document.activeElement!==$('wallName'))$('wallName').value=state.pages[selected];
 for(const [key,[input,out]] of Object.entries(wallRanges)){
  if(!$(input).matches(':active'))$(input).value=o[key];
  $(out).value=$(input).value+'%';
 }
 for(const k of Object.keys(wallWidgets)){
  const on=o[k]>=0;
  $('enable-'+k).checked=on;
  $('pos-'+k).disabled=!on;
  $('pos-'+k).value=on?o[k]:wallDefaults[k];
 }
 $('wInk').value=o.ink;
 $('noWidgets').disabled=Object.keys(wallWidgets).every(k=>o[k]===-1);
 [...$('wSize').children].forEach((b,i)=>b.setAttribute('aria-pressed',o.size===[80,100,120][i]));
}
function initWall(){
 try{for(const id of JSON.parse(localStorage.getItem('wall-favourites')||'[]'))wallStars.add(id)}catch{}
 $('workshop').onclick=()=>{
  $('wallSearch').value='';$('wallFilter').value='all';$('wallDialog').showModal();wallStream($('wallFrame'),null);wallStream($('layoutFrame'),null);scanWall()
 };
 $('wallClose').onclick=()=>$('wallDialog').close();
 $('wallDialog').onclose=()=>{wallRequest++;selectWall(null);$('wallGrid').replaceChildren();wallRows=[];styles()};
 $('wallFilter').onchange=$('wallSearch').oninput=wallList;
 $('wallReload').onclick=scanWall;
 $('loopSeconds').oninput=updateLength;
 for(const btn of $('loopPresets').children)btn.onclick=()=>{$('loopSeconds').value=btn.textContent;updateLength()};
 $('editLength').onclick=()=>{
  $('wallSearch').value=selected.slice(2);$('wallFilter').value='scene';
  $('wallDialog').showModal();wallStream($('wallFrame'),null);wallStream($('layoutFrame'),null);scanWall(selected)
 };
 $('recordAgain').onclick=async()=>{
  const row=wallChoice;
  if(!isScene(row?.id)||!$('loopSeconds').reportValidity())return;
  addingWall=true;updateLength();
  const res=await post({action:'recordScene',id:row.id,seconds:$('loopSeconds').valueAsNumber});
  addingWall=false;updateLength();
  if(!res&&wallChoice===row)$('wallAction').textContent='无法重新录制，请检查原场景是否已下载。'
 };
 $('cancelJob').onclick=()=>{if(state.conversion?.busy)post({action:'cancelConversion',id:state.conversion.id})};
 $('addWall').onclick=async()=>{
  if(!wallChoice)return;
  const row=wallChoice;
  if(state.videos[row.id]){
   $('wallDialog').close();rot=false;choose(row.id);render();
   $('rows').querySelector('[data-id="'+row.id+'"]')?.scrollIntoView({block:'nearest'});
   return
  }
  addingWall=true;$('addWall').disabled=true;
  const res=await post({action:'addVideo',id:row.id,seconds:isScene(row.id)?$('loopSeconds').valueAsNumber:undefined});
  addingWall=false;
  if(!$('wallDialog').open)return;
  if(res)wallList();
  if(wallChoice===row){
   selectWall(row);
   if(!res||!res.conversion?.busy||!isScene(row.id))$('wallAction').textContent=res?'已加入。点击上方按钮切换，也可继续挑选。':'无法添加，请检查订阅后刷新。';
  }
  else selectWall(wallChoice)
 };
 $('wallName').onchange=()=>editWall({},$('wallName').value.trim()||state.pages[selected]);
 $('resetVideo').onclick=()=>editWall(wallDefaults);
 $('noWidgets').onclick=()=>editWall({clock:-1,cpu:-1,gpu:-1});
 $('wInk').onchange=()=>editWall({ink:$('wInk').value});
 [...$('wSize').children].forEach((b,i)=>b.onclick=()=>editWall({size:[80,100,120][i]}));
 for(const [k,name] of Object.entries(wallWidgets)){
  const el=document.createElement('div');el.className='field';
  el.innerHTML='<label><input type="checkbox" id="enable-'+k+'">'+name+'</label><select id="pos-'+k+'" aria-label="'+name+'位置"></select>';
  $('widgetList').append(el);
  const select=$('pos-'+k);
  wallSlots.forEach((t,i)=>select.add(new Option(t,i)));
  select.onchange=()=>positionWall(k,+select.value);
  $('enable-'+k).onchange=e=>positionWall(k,e.target.checked?+select.value:-1);
 }
 for(const [k,[input,out]] of Object.entries(wallRanges)){
  $(input).oninput=()=>{$(out).value=$(input).value+'%';if(performance.now()-wallLast>100){wallLast=performance.now();editWall({[k]:+$(input).value})}};
  $(input).onchange=()=>editWall({[k]:+$(input).value});
 }
 const frame=$('wallFrame');
 frame.addEventListener('wheel',e=>{
  if(!state.videos[selected]||!e.deltaY||e.ctrlKey)return;
  e.preventDefault();
  editWall({zoom:Math.max(100,Math.min(200,state.videos[selected].zoom-5*Math.sign(e.deltaY)))});
 },{passive:false});
 frame.onerror=()=>{if(frame.hasAttribute('src'))frame.removeAttribute('src')};
 frame.onpointerdown=e=>{
  if(!state.videos[selected])return;
  frame.setPointerCapture(e.pointerId);
  wallDrag={page:selected,x:e.clientX,y:e.clientY,options:state.videos[selected]};
 };
 frame.ondragstart=()=>false;
 frame.onpointermove=frame.onpointerup=e=>{
  if(!wallDrag||wallDrag.page!==selected)return;
  const finish=e.type==='pointerup';
  if(!finish&&performance.now()-wallLast<100)return;
  const translate=(prev,delta,extent)=>extent<=0?prev:Math.max(0,Math.min(100,Math.round(prev-delta*100/(frame.clientWidth*extent))));
  wallLast=performance.now();
  const o=wallDrag.options,zoom=o.zoom/100,scene=isScene(selected);
  editWall({x:translate(o.x,e.clientX-wallDrag.x,scene?16/9*zoom-1:1),y:translate(o.y,e.clientY-wallDrag.y,scene?zoom-1:1)});
  if(finish)wallDrag=null;
 };
 frame.onlostpointercapture=()=>wallDrag=null;
 document.addEventListener('visibilitychange',()=>{if(state&&!exiting){sampleWall();styles()}});
}

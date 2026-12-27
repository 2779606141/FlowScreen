'use strict';
const wallDefaults={x:50,y:50,zoom:100,shade:60,clock:1,cpu:6,gpu:8,size:100,ink:'white'};
const wallSlots=['左上','顶部居中','右上','左侧居中','正中','右侧居中','左下','底部居中','右下'];
const wallWidgets={clock:'时间',cpu:'CPU 温度',gpu:'GPU 温度'};
const wallRanges={zoom:['wZoom','wRatio'],x:['wX','wLeft'],y:['wY','wTop'],shade:['wShade','wPercent']};
let wallRows=[],wallChoice=null,wallRequest=0,wallDrag=null,wallLast=0;
const wallStars=new Set();
function wallStream(img,url){
 if(!url){if(img.hasAttribute('src'))img.removeAttribute('src');img.hidden=true;return}
 if(img.getAttribute('src')!==url)img.src=url;
 img.hidden=false;
}
function sampleWall(){
 const show=wallChoice&&$('wallDialog').open&&!document.hidden;
 $('sampleHint').hidden=!!show;
 const stream=show&&wallChoice.id===state.mode&&!state.sleeping?'/wall/live?id=':'/wall/sample?id=';
 wallStream($('sampleImage'),show?stream+wallChoice.id:null);
}
function wallList(){
 const q=$('wallSearch').value.trim().toLowerCase(),filter=$('wallFilter').value;
 const rows=wallRows.filter(r=>(r.name.toLowerCase().includes(q)||r.id.slice(1).includes(q))&&
  (filter==='star'?wallStars.has(r.id):filter==='added'?!!state.videos[r.id]:true));
 $('wallCount').textContent=wallRows.length?'显示 '+rows.length+' / '+wallRows.length+' 个本机视频 · 仅 MP4':'没有找到已下载的视频壁纸，请检查 Steam 库后刷新。';
 const grid=$('wallGrid'),scroll=grid.scrollTop;
 grid.replaceChildren();
 for(const r of rows){
  const card=document.createElement('div');card.className='wallCard';
  const pick=btn('预览 '+r.name,'wallPick','<img loading="lazy" alt=""><span></span>',()=>selectWall(r));
  pick.dataset.id=r.id;pick.setAttribute('aria-pressed',r.id===wallChoice?.id);
  pick.firstChild.src='/wall/thumb?id='+r.id;
  pick.lastChild.textContent=r.name;
  const star=btn((wallStars.has(r.id)?'取消收藏 ':'收藏 ')+r.name,'star',wallStars.has(r.id)?'★':'☆',()=>{
   if(wallStars.has(r.id))wallStars.delete(r.id);else wallStars.add(r.id);
   try{localStorage.setItem('wall-favourites',JSON.stringify([...wallStars]))}catch{}
   wallList()
  });
  star.setAttribute('aria-pressed',wallStars.has(r.id));card.append(pick,star);
  if(state.videos[r.id]){
   const flag=document.createElement('small');flag.textContent='已加入';card.append(flag);
  }
  grid.append(card);
 }
 grid.scrollTop=scroll;
}
function selectWall(row){
 wallChoice=row;
 $('sampleName').textContent=row?.name||'';
 $('addWall').disabled=!row;
 const added=!!state.videos[row?.id];
 $('addWall').textContent=added?'切换到此页':'加入页面库';
 $('wallAction').textContent=added?'切换后可设置取景和小组件。':'预览和添加都不会切换实屏。';
 for(const b of $('wallGrid').querySelectorAll('.wallPick'))b.setAttribute('aria-pressed',b.dataset.id===row?.id);
 sampleWall();
}
async function scanWall(){
 const id=++wallRequest;
 $('wallGrid').replaceChildren();selectWall(null);
 $('wallCount').textContent='正在读取本机 Steam 订阅…';
 try{
  const r=await fetch('/api/wallpapers',{headers:{'X-Flow':token}});
  if(!r.ok)throw Error();
  const data=await r.json();if(id!==wallRequest)return;
  wallRows=data.videos;wallList()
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
 $('workshop').disabled=!token;
 $('videoPane').hidden=!movie;
 const show=movie&&state.mode===selected&&!document.hidden&&!state.sleeping&&!exiting&&!$('wallDialog').open;
 const frame=$('wallFrame');
 wallStream(frame,show?'/wall/live?id='+selected:null);
 if(!movie)return;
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
  $('wallSearch').value='';$('wallFilter').value='all';$('wallDialog').showModal();wallStream($('wallFrame'),null);scanWall()
 };
 $('wallClose').onclick=()=>$('wallDialog').close();
 $('wallDialog').onclose=()=>{wallRequest++;selectWall(null);$('wallGrid').replaceChildren();wallRows=[];wallView(!!state.videos[selected])};
 $('wallFilter').onchange=$('wallSearch').oninput=wallList;
 $('wallReload').onclick=scanWall;
 $('addWall').onclick=async()=>{
  if(!wallChoice)return;
  const row=wallChoice;
  if(state.videos[row.id]){
   $('wallDialog').close();rot=false;choose(row.id);render();
   $('rows').querySelector('[data-id="'+row.id+'"]')?.scrollIntoView({block:'nearest'});
   return
  }
  $('addWall').disabled=true;
  const res=await post({action:'addVideo',id:row.id});
  if(!$('wallDialog').open)return;
  if(res)wallList();
  if(wallChoice===row){
   selectWall(row);
   $('wallAction').textContent=res?'已加入。点击上方按钮切换，也可继续挑选。':'无法添加，请检查订阅后刷新。';
  }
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
  const translate=(prev,delta)=>Math.max(0,Math.min(100,Math.round(prev-delta*100/frame.clientWidth)));
  wallLast=performance.now();
  editWall({x:translate(wallDrag.options.x,e.clientX-wallDrag.x),y:translate(wallDrag.options.y,e.clientY-wallDrag.y)});
  if(finish)wallDrag=null;
 };
 frame.onlostpointercapture=()=>wallDrag=null;
 document.addEventListener('visibilitychange',()=>{if(state&&!exiting){sampleWall();wallView(!!state.videos[selected])}});
}

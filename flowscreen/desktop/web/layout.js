'use strict';
// Each page keeps a separate composition. The existing editor owns the classic version.
const layerNames={media:'素材',glass:'玻璃光带',clock:'时间',date:'日期',cpu:'CPU',gpu:'GPU',perf:'性能曲线',memory:'内存空间',week:'一周日历',ai:'AI 监控',multi:'AI 多任务'};
const layerFonts={wide:'宽体',electro:'电子',segment:'数码管'};
const layerColors={white:'纯白',ice:'冰蓝',mint:'薄荷'};
const layoutHistory=new Map();
let layerPage='',layerKey='',layerMode='crop',layerDrag=null,layerLast=0,fieldSignature='',listSignature='',undoStamp=0;
const layoutSpec=()=>state?.layouts?.[selected];
const inLayout=()=>!!layoutSpec()?.enabled;
const layerPrimary=()=>selected.startsWith('u')||selected.startsWith('v')?'media':selected;
const layerMedia=()=>Object.fromEntries(Object.entries(state.pages).filter(([k])=>k.startsWith('u')||k.startsWith('v')));
const layerName=k=>k==='media'?(layoutSpec().source.startsWith('u')?'图片':isScene(layoutSpec().source)?'场景':'视频'):layerNames[k];
const layoutCrop=()=>layerKey==='media'&&layerMode==='crop';
function layoutHint(){
 if(state.sleeping)return '实屏已熄屏，布局已保存';
 if(!layerKey)return '点「添加组件」选择内容';
 return layoutCrop()?'拖动取景 · 滚轮缩放 · 选「移动画框」改变位置':'点选图层并拖动 · 滚轮调整大小';
}
function rememberLayout(field){
 const stack=layoutHistory.get(selected)||[],now=performance.now();
 if(!field||stack.at(-1)?.field!==field||now-undoStamp>550){
  stack.push({field,spec:structuredClone(layoutSpec())});
  if(stack.length>24)stack.shift();
 }
 undoStamp=now;layoutHistory.set(selected,stack);
}
function saveLayout(spec){
 state.layouts[selected]=spec;
 return post({action:'layout',id:selected,spec});
}
function modifyLayer(edit,field){
 if(!inLayout())return;
 rememberLayout(field);
 const spec=structuredClone(layoutSpec());
 edit(spec,spec.layers[layerKey]);
 saveLayout(spec);
}
function layerRect(k,spec){
 const l=spec.layers[k],w=l.size;
 let ratio=0.4;
 if(k==='media')ratio=spec.height/100;
 if(k==='multi')ratio=1;
 if(k==='clock')ratio=l.look==='badge'?53/122:0.3;
 if(k==='date')ratio=96/360;
 if(k==='cpu'||k==='gpu')ratio=l.look==='badge'?43/106:128/(['bar','steps'].includes(l.look)?184:132);
 const h=w*ratio;
 return {left:(100-w)*l.x/100,top:(100-h)*l.y/100,width:w,height:h};
}
function layerSelect(key){
 layerKey=key;layerMode='crop';render();
}
function layerInput(id,label,value,options,min=0,max=100){
 const row=document.createElement('label');
 row.className='field';row.textContent=label;
 const el=document.createElement(options?'select':'input');
 el.id='layer-'+id;
 row.append(el);
 if(options){
  for(const [k,title] of Object.entries(options))el.add(new Option(title,k));
 }else{
  el.type='range';el.min=min;el.max=max;
  row.append(document.createElement('output'));
 }
 const apply=finish=>{
  if(!finish&&performance.now()-layerLast<70)return;
  const val=options?(typeof value==='boolean'?el.value==='true':el.value):+el.value;
  const field=Object.hasOwn(layoutSpec().layers[layerKey],id)?layerKey:null;
  if((field?layoutSpec().layers[field]:layoutSpec())[id]===val)return;
  layerLast=performance.now();
  modifyLayer((s,l)=>{
   (field?l:s)[id]=val;
   if(id==='source')Object.assign(s,{panX:50,panY:50,zoom:100});
   if(id==='look'&&val==='badge'&&l.ink==='auto')l.ink='white';
   if(id==='look'&&layerKey==='clock'&&val==='badge'&&l.size>55)Object.assign(l,{size:27,shade:55})
  },options?null:layerKey+id);
 };
 if(!options)el.oninput=()=>{row.lastChild.value=el.value+'%';apply(false)};
 el.onchange=()=>apply(true);
 $('layerInputs').append(row);
}
function layerFields(spec){
 const item=spec.layers[layerKey];
 $('layerFields').hidden=!item;
 $('layerBox').hidden=!item||$('layoutFrame').hidden;
 if(!item)return;
 const rect=layerRect(layerKey,spec);
 for(const [k,v] of Object.entries(rect))$('layerBox').style[k]=v+'%';
 const focus=layoutCrop();
 $('layerTitle').textContent=layerName(layerKey);
 $('layoutFocus').hidden=layerKey!=='media';
 [...$('layoutFocus').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===+!focus));
 const visible=spec.order.filter(k=>spec.layers[k].on);
 $('layerFront').disabled=layerKey===visible.at(-1);
 $('layerBack').disabled=layerKey===visible[0];
 const sig=[layerKey,item.look,focus,layerKey==='media'?JSON.stringify(layerMedia()):''].join('/');
 if(fieldSignature!==sig){
  fieldSignature=sig;
  $('layerInputs').replaceChildren();
  const input=(id,title,choices,min,max)=>layerInput(id,title,item[id]??spec[id],choices,min,max);
  if(focus){
   input('source','素材',layerMedia());
   input('fit','适配方式',{cover:'铺满画框',contain:'完整显示'});
   input('zoom','缩放',null,100,400);
   input('panX','水平取景');
   input('panY','垂直取景');
   input('height','画框高宽比',null,10,100);
  }else{
   if(layerKey==='media')input('height','画框高宽比',null,10,100);
   if(item.clear!==undefined)input('clear','卡片背景',{true:'去除暗底',false:'保留原底'});
   if(layerKey==='multi')input('native','内置时钟',{true:'跟随场景',false:'隐藏'});
   if(layerKey==='clock')input('look','时间样式',{badge:'小号悬浮',...layerFonts});
   if(layerKey==='date')input('look','日期格式',{short:'月 / 日',long:'年.月.日',weekday:'星期 + 月日'});
   const gauge=['cpu','gpu'].includes(layerKey);
   if(gauge){
    input('look','指示器',{badge:'小号悬浮',ring:'圆环',tick:'刻度环',bar:'横向条',steps:'分段条'});
    if(item.look!=='badge'){
     input('font','数字字体',layerFonts);
     input('palette','指示配色',Object.fromEntries(Object.entries(palettes).map(([k,v])=>[k,v[0]])));
    }
   }
   if(item.ink)input('ink','文字颜色',gauge&&item.look!=='badge'?{...layerColors,auto:'随指示器'}:layerColors);
   input('size','宽度',null,20,100);
   input('x','水平位置');
   input('y','垂直位置');
   if(item.shade!==undefined)input('shade','底色浓度');
  }
  input('opacity','不透明度',null,5,100);
 }
 for(const el of $('layerInputs').querySelectorAll('input,select')){
  const id=el.id.slice(6);
  const val=item[id]??spec[id];
  if(el.type==='range'&&el.matches(':active'))continue;
  el.value=String(val);
  if(el.type==='range'){
   el.nextElementSibling.value=val+'%';
   el.disabled=(id==='x'&&rect.width===100)||(id==='y'&&rect.height===100);
  }
 }
}
function layoutView(){
 const spec=layoutSpec(),active=inLayout(),frame=$('layoutFrame');
 $('layoutOpen').textContent=active?'切回原版':spec?'继续自由布局':'自由布局';
 $('layoutOpen').setAttribute('aria-pressed',active);
 $('layoutPane').hidden=!active;
 if(!active){
  wallStream(frame,null);$('layerBox').hidden=true;layerPage='';layerDrag=null;return false
 }
 document.body.dataset.page=selected;
 if(layerPage!==selected){
  layerPage=selected;layerKey=layerPrimary();layerMode='crop';layerDrag=null;
 }
 scenePin=null;demoEvent='';demoPage=0;
 $('previewLabel').textContent='屏幕预览';
 $('glass').pause();
 for(const k of ['face','glass','strip','backToLive','multiFrame','classic','scenes'])$(k).hidden=true;
 wallView(false);
 const show=state.mode===selected&&!document.hidden&&!state.sleeping&&!exiting&&!$('wallDialog').open;
 wallStream(frame,show?'/wall/live?id='+selected:null);
 const visible=spec.order.filter(k=>spec.layers[k].on).reverse();
 if(!visible.includes(layerKey))layerKey=visible[0]||'';
 $('layoutTemplates').hidden=!spec.source;
 $('layoutUndo').disabled=!layoutHistory.get(selected)?.length;
 const sig=JSON.stringify([selected,visible,layerKey,state.pages,spec.source]);
 if(sig!==listSignature){
  listSignature=sig;
  $('layerList').replaceChildren();
  for(const k of visible){
   const b=document.createElement('button');
   b.textContent=layerName(k);b.dataset.layer=k;b.setAttribute('aria-pressed',k===layerKey);
   b.onclick=()=>layerSelect(k);$('layerList').append(b)
  }
  const add=$('layerAdd');
  add.replaceChildren(new Option('＋ 添加组件',''));
  for(const k of spec.order)if(k!=='media'&&!spec.layers[k].on)add.add(new Option(layerName(k),k));
  if(!spec.layers.media.on){
   const group=document.createElement('optgroup');group.label='页面库素材';
   for(const [id,name] of Object.entries(layerMedia()))group.append(new Option(name,id));
   if(group.children.length)add.append(group);
  }
  add.disabled=add.options.length===1;
 }
 const copy=$('layoutCopy');
 const available=Object.keys(state.layouts).filter(k=>k!==selected);
 const copySig=JSON.stringify(available.map(k=>[k,state.pages[k]]));
 if(copy.dataset.list!==copySig){
  copy.dataset.list=copySig;
  copy.replaceChildren(new Option(available.length?'选择其他页面':'暂无其他布局',''));
  for(const k of available)copy.add(new Option(state.pages[k],k));
  copy.disabled=!available.length;
 }
 $('layoutNote').textContent=state.legacy?.includes(spec.source)?'旧图片只保留了中间区域。重新导入原图即可重新取景。':visible.length?'图层从前到后排列 · 点击名称编辑':'暂无可见图层，添加组件即可显示。';
 layerFields(spec);
 return true;
}
function moveLayer(s,k,front){
 s.order=s.order.filter(x=>x!==k);
 if(front)s.order.push(k);else s.order.unshift(k);
}
function initLayout(){
 $('layoutOpen').onclick=()=>{
  const spec=layoutSpec();
  if(spec)saveLayout({...spec,enabled:!spec.enabled});
  else post({action:'layout',id:selected,preset:'current'});
 };
 $('layoutUndo').onclick=()=>{
  const item=layoutHistory.get(selected)?.pop();
  if(item){undoStamp=0;saveLayout(item.spec)}
 };
 for(const b of $('layoutTemplates').children)b.onclick=()=>{
  rememberLayout();layerKey='media';layerMode='crop';
  post({action:'layout',id:selected,preset:b.dataset.preset});
 };
 $('layoutCopy').onchange=e=>{
  const from=state.layouts[e.target.value];e.target.value='';
  if(!from)return;
  modifyLayer(s=>{
   const keep=s.source&&!from.source;
   for(const k of s.order)if(!keep||k!=='media')s.layers[k]=structuredClone(from.layers[k]);
   s.order=from.order.slice();
   if(from.source)s.height=from.height;
   if(!s.source&&from.source)for(const k of ['source','fit','panX','panY','zoom'])s[k]=from[k];
  });
 };
 $('layerAdd').onchange=e=>{
  const key=e.target.value;e.target.value='';
  if(!key)return;
  const media=!!layerMedia()[key];
  layerKey=media?'media':key;layerMode='crop';
  modifyLayer((s,l)=>{
   l.on=true;
   if(media&&s.source!==key)Object.assign(s,{source:key,height:100,panX:50,panY:50,zoom:100});
   moveLayer(s,layerKey,!media)
  });
 };
 $('layerHide').onclick=()=>modifyLayer((s,l)=>{l.on=false});
 $('layerFront').onclick=()=>modifyLayer(s=>moveLayer(s,layerKey,true));
 $('layerBack').onclick=()=>modifyLayer(s=>moveLayer(s,layerKey,false));
 [...$('layoutFocus').children].forEach((b,i)=>b.onclick=()=>{layerMode=i?'move':'crop';render()});
 const frame=$('layoutFrame');
 frame.onerror=()=>{if(frame.hasAttribute('src'))frame.removeAttribute('src')};
 frame.onpointerdown=e=>{
  if(!inLayout()||!e.isPrimary||e.button!==0)return;
  const s=layoutSpec(),bounds=frame.getBoundingClientRect();
  const x=(e.clientX-bounds.left)*100/bounds.width,y=(e.clientY-bounds.top)*100/bounds.height;
  const hit=s.order.slice().reverse().find(k=>{
   const r=layerRect(k,s);
   return s.layers[k].on&&x>=r.left&&y>=r.top&&x<=r.left+r.width&&y<=r.top+r.height;
  });
  if(!hit)return;
  if(hit!==layerKey)layerSelect(hit);
  frame.setPointerCapture(e.pointerId);
  layerDrag={key:hit,page:selected,id:e.pointerId,s,x:e.clientX,y:e.clientY,rect:layerRect(hit,s),width:bounds.width,crop:layoutCrop()};
  undoStamp=0;
 };
 const limit=v=>Math.min(100,Math.max(0,Math.round(v)));
 frame.onpointermove=frame.onpointerup=e=>{
  const d=layerDrag;
  if(!d||d.id!==e.pointerId||d.page!==selected||d.key!==layerKey)return;
  if(e.type==='pointerup')layerDrag=null;
  else if(performance.now()-layerLast<70)return;
  const dx=(e.clientX-d.x)*100/d.width,dy=(e.clientY-d.y)*100/d.width;
  const old=d.s.layers[d.key],r=d.rect;
  const pos=(v,delta,size)=>size>=100?v:limit(v+delta*100/(100-size));
  // In contain mode unused space moves in the same direction as the pointer.
  const ratio=(state.aspect[d.s.source]||16/9)*d.s.height/100;
  const scale=(d.s.fit==='cover'?Math.max(1,1/ratio):Math.min(1,1/ratio))*d.s.zoom/100;
  const pan=(v,delta,span)=>Math.abs(span)<.1?v:limit(v+delta*100/span);
  const next=d.crop?{panX:pan(d.s.panX,dx,r.width*(1-scale*ratio)),panY:pan(d.s.panY,dy,r.height*(1-scale))}:
    {x:pos(old.x,dx,r.width),y:pos(old.y,dy,r.height)};
  const current=layoutSpec();
  if(equal(next,d.crop?current:current.layers[d.key]))return;
  layerLast=performance.now();
  modifyLayer((s,l)=>Object.assign(d.crop?s:l,next),d.key+'drag');
 };
 frame.onlostpointercapture=()=>layerDrag=null;
 frame.addEventListener('wheel',e=>{
  if(!layerKey||!inLayout()||e.ctrlKey||!e.deltaY)return;
  e.preventDefault();
  const delta=Math.sign(e.deltaY);
  modifyLayer((s,l)=>{
   if(layoutCrop())s.zoom=Math.max(100,Math.min(400,s.zoom-delta*5));
   else l.size=Math.max(20,Math.min(100,l.size-delta*2));
  },layerKey+'wheel');
 },{passive:false});
}

'use strict';
// A tab owns its drafts across page switches. Only Save commits a layout.
const isMusicLayer=key=>state.musicLayers.includes(key);
const musicLooks={
 lyrics:{single:'单行',three:'三行滚动',five:'五行滚动'},
 aura:{flow:'随封面流动',still:'静态取色'},disc:{vinyl:'旋转黑胶',circle:'圆形封面',rounded:'圆角封面',square:'方形封面'},
 songProgress:{ring:'沿封面轮廓',bar:'横向',vertical:'竖向'},songTime:{time:'已播 / 总时长',remaining:'剩余时间'},
 spectrum:{mirror:'镜像频谱',bars:'频谱柱',wave:'波点'},songTitle:{scroll:'超长滚动',clip:'固定'},songArtist:{scroll:'超长滚动',clip:'固定'}
};
const layerFonts={wide:'宽体',electro:'电子',segment:'数码管'};
const layerColors={white:'纯白',ice:'冰蓝',mint:'薄荷'};
const layoutHistory=new Map(),editor=crypto.randomUUID();
const editing=()=>state?.layoutEditors?.[selected]===editor;
const hasDrafts=()=>Object.values(state?.layoutEditors||{}).includes(editor);
function overview(spec,visible){
 const movie=state.videos?.[selected],other=state.layoutEditors[selected];
 $('overviewState').textContent=other?'其他窗口编辑中':'已保存';
 const rows=$('overviewRows');
 const entries=visible.slice().reverse().map(k=>{
  const item=spec.layers[k];
  let detail=item.size+'%';
  if(k==='media')detail=item.size+'% × '+spec.height+'%';
  else if(k==='cpu'||k==='gpu')detail=({ring:'圆环',tick:'刻度环',bar:'横向条',steps:'分段条',badge:'数字'})[item.look]||detail;
  return [layerName(k),detail]
 });
 if(!entries.length)entries.push(['暂无显示内容','点击编辑布局']);
 const signature=JSON.stringify(entries);
 if(rows.dataset.items!==signature){
  rows.dataset.items=signature;rows.replaceChildren();
  for(const [title,value] of entries){
   const row=document.createElement('div'),name=document.createElement('span'),size=document.createElement('small');
   row.className='field';name.textContent=title;size.textContent=value;
   row.append(name,size);rows.append(row)
  }
 }
 $('movieInfo').hidden=!movie;
 if(movie){
  const title=$('movieTitle');
  if(document.activeElement!==title||title.dataset.page!==selected){
   title.dataset.page=selected;title.value=state.pages[selected]
  }
  $('movieDuration').hidden=!isScene(selected);
  if(isScene(selected))$('movieDuration').textContent='场景循环 '+(state.loops?.[selected]?.seconds||5)+' 秒 · 调整时长'
 }
}
function initEditor(){
 $('movieTitle').onchange=e=>{
  if(e.target.dataset.page===selected)editWall({},e.target.value.trim()||state.pages[selected]);
 };
 $('movieDuration').onclick=()=>$('editLength').click();
 $('layoutOpen').onclick=()=>{
  const id=selected,takeOver=state.layoutEditors[id];
  const begin=()=>{
   if(id!==selected)return;
   layoutHistory.delete(id);undoStamp=0;layerPage='';fieldSignature='';listSignature='';
   return post({action:'beginLayout',id,editor,takeOver})
  };
  if(!takeOver)return begin();
  modal('接手这份草稿？','<p>另一个窗口正在编辑此页。接手后会保留当前调整，原窗口将停止编辑。</p>',()=>{$('modal').close();return begin()},'接手编辑');
  $('cancelExit').hidden=false
 };
 for(const [button,action,text] of [['layoutSave','saveLayout','已保存当前页面'],['layoutCancel','cancelLayout','已恢复编辑前的布局']]){
  $(button).onclick=async()=>{
   if(!editing()||pending)return;
   const id=selected;
   if(await post({action,id,editor},text))layoutHistory.delete(id)
  }
 }
 $('priorLayout').onclick=()=>{
  rememberLayout();
  post({action:'layout',editor,id:selected,preset:'prior'},'已导入历史布局，可撤销')
 };
 $('layoutDefault').onclick=()=>{
  const id=selected;
  modal('恢复默认布局？','<p>仅将本页的图层和取景恢复到初始状态。可撤销，点击保存后才会保留。已存模板不受影响。</p>',()=>{
   $('modal').close();
   if(id!==selected||!editing())return;
   rememberLayout();layerKey=layerPrimary();layerMode='crop';
   return post({action:'layout',id,editor,preset:'default'},'已恢复默认布局，可撤销')
  },'恢复默认布局');
  $('cancelExit').hidden=false
 };
 window.addEventListener('beforeunload',e=>{
  if(!exiting&&hasDrafts()){e.preventDefault();e.returnValue=true}
 });
 window.addEventListener('pagehide',()=>{
  if(!token||exiting||!hasDrafts())return;
  fetch('/api/control',{method:'POST',headers:{'Content-Type':'application/json','X-Flow':token},
   body:JSON.stringify({action:'closeEditor',editor}),keepalive:true}).catch(()=>{})
 });
 window.addEventListener('pageshow',e=>{if(e.persisted)refresh()})
}
let layerPage='',layerKey='',layerMode='crop',layerDrag=null,layerLast=0,fieldSignature='',listSignature='',undoStamp=0;
const layoutSpec=()=>state?.layouts?.[selected];
const inLayout=()=>!!layoutSpec()?.enabled;
const layerPrimary=()=>selected==='music'?'disc':selected.startsWith('u')||selected.startsWith('v')?'media':selected;
const layerMedia=()=>Object.fromEntries(Object.entries(state.pages).filter(([k])=>k.startsWith('u')||k.startsWith('v')));
const layerName=k=>k.startsWith('sensor_')?layoutSpec().layers[k].label:k==='media'?(layoutSpec().source.startsWith('u')?'图片':isScene(layoutSpec().source)?'场景':'视频'):state.layerLabels[k];
const layoutCrop=()=>layerKey==='media'&&layerMode==='crop';
function layoutHint(){
 if(!editing())return state.layoutEditors[selected]?'其他窗口正在编辑此页':'点击「编辑布局」调整画面和组件';
 if(state.sleeping)return '实屏已熄屏，保存后亮屏生效';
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
function previewLayout(spec){
 state.layouts[selected]=spec;
 return post({action:'layout',editor,id:selected,spec});
}
// Keep a standard outline paired with the cover. Once moved or resized
// independently, the progress layer retains the user's own geometry.
function discOutline(disc){
 const size=Math.min(100,disc.size+4);
 const axis=v=>size===100?50:Math.max(0,Math.min(100,Math.round((v*(100-disc.size)-200)/(100-size))));
 return {x:axis(disc.x),y:axis(disc.y),size};
}
function modifyLayer(edit,field){
 if(!editing())return;
 rememberLayout(field);
 const spec=structuredClone(layoutSpec());
 const {disc,songProgress:progress}=spec.layers;
 const paired=layerKey==='disc'&&progress.look==='ring'&&equal(discOutline(disc),progress);
 edit(spec,spec.layers[layerKey]);
 if(paired&&spec.layers.lyrics.on===layoutSpec().layers.lyrics.on)Object.assign(progress,discOutline(disc));
 previewLayout(spec);
}
// The two editions exchange only their music geometry. All other component
// switches, text styles, lyric settings and manually added layers stay shared.
function showMusicLayer(spec,key,on){
 const item=spec.layers[key];
 if(key==='lyrics'&&item.on!==on){
  for(const [name,other] of Object.entries(spec.musicAlt)){
   const layer=spec.layers[name];
   for(const prop of Object.keys(other))[layer[prop],other[prop]]=[other[prop],layer[prop]];
  }
 }
 item.on=on;
}
function toggleMusic(key,on){
 if(layoutSpec().layers[key].on===on)return;
 if(on)layerKey=key;
 modifyLayer(s=>showMusicLayer(s,key,on));
}
function layerRect(k,spec){
 const l=spec.layers[k],w=l.size;
 let ratio=0.4;
 if(k==='media')return {left:(100-w)*l.x/100,top:(100-spec.height)*l.y/100,width:w,height:spec.height};
 if(k==='multi'||k==='disc'||k==='aura')ratio=1;
 if(k==='songProgress'){
  const wide=l.look==='vertical'?w*.045:w,high=l.look==='bar'?w*.045:w;
  return {left:(100-wide)*l.x/100,top:(100-high)*l.y/100,width:wide,height:high}
 }
 if(k==='spectrum')ratio=.18;
 if(['songTitle','songArtist'].includes(k))ratio=.12;
 if(k==='songTime')ratio=Math.max(.16,18/(w*4.8));
 if(k==='lyrics')ratio=({single:1,three:3,five:5}[l.look])*Math.max(.078*l.scale/100,12/(w*4.8));
 if(k==='clock')ratio=l.look==='badge'?53/122:0.3;
 if(k==='date')ratio=96/360;
 if(k==='cpu'||k==='gpu')ratio=l.look==='badge'?43/106:128/(['bar','steps'].includes(l.look)?184:132);
 const h=w*ratio;
 return {left:(100-w)*l.x/100,top:(100-h)*l.y/100,width:w,height:h};
}
function layerSelect(key){
 layerKey=key;layerMode='crop';render();
}
function fieldValue(id,val){
 if(id==='offset')return val===0?'0 秒':(val>0?'早 ':'晚 ')+(Math.abs(val)/1000).toFixed(1)+' 秒';
 return val+'%';
}
function progressPositions(spec){
 return selected==='music'&&!spec.layers.lyrics.on?
  {ring:[50,9],bar:[50,60],vertical:[82,9]}:{ring:[50,6],bar:[50,46],vertical:[76,6]};
}
function resetLayerValue(id,el,apply){
 const spec=layoutSpec(),layer=spec.layers[layerKey];
 if(!layer||state.mode!==selected||!state.layoutDefaults)return;
 const base=state.layoutDefaults;
 let value=base.layers[layerKey]?.[id]??base[id];
 if(layerKey.startsWith('sensor_'))value=({x:50,y:50,size:38,opacity:100,shade:65,ink:'white',digits:'auto',look:'stack'})[id];
 if(layerKey==='songProgress'){
  if(layer.look==='ring'&&spec.layers.disc.on&&['x','y','size'].includes(id))value=discOutline(spec.layers.disc)[id];
  else if(id==='x'||id==='y')value=progressPositions(spec)[layer.look][id==='x'?0:1];
 }
 if(id==='source')value=layerMedia()[selected]?selected:el.dataset.initial;
 if(id==='ink'&&value==='auto'&&layer.look==='badge')value='white';
 if(id==='height')value=100;
 if(value===undefined)return;
 el.value=String(value);
 apply(true,true);
}
function layerInput(id,label,value,options,min=0,max=100){
 const row=document.createElement('label');
 row.className='field';row.textContent=label;
 const el=document.createElement(options?'select':'input');
 el.id='layer-'+id;
 if(id==='source')el.dataset.initial=value;
 row.append(el);
 if(options){
  for(const [k,title] of Object.entries(options))el.add(new Option(title,k));
 }else{
  el.type='range';el.min=min;el.max=max;
  if(id==='offset')el.step=100;
  row.append(document.createElement('output'));
 }
 const apply=(finish,reset=false)=>{
  if(!finish&&performance.now()-layerLast<70)return;
  const val=options?(typeof value==='boolean'?el.value==='true':el.value):+el.value;
  const field=Object.hasOwn(layoutSpec().layers[layerKey],id)?layerKey:null;
  if((field?layoutSpec().layers[field]:layoutSpec())[id]===val)return;
  layerLast=performance.now();
  modifyLayer((s,l)=>{
   if(layerKey==='songProgress'&&id==='look'){
    const pos=progressPositions(s);
    const [x,y]=pos[l.look],outline=discOutline(s.layers.disc);
    if((l.look==='ring'&&equal(outline,l))||(l.x===x&&l.y===y)){
     if(val==='ring'&&s.layers.disc.on)Object.assign(l,outline);
     else [l.x,l.y]=pos[val];
    }
   }
   (field?l:s)[id]=val;
   if(layerKey==='media'&&(id==='height'||id==='size'))s.zoom=Math.max(minZoom(s),s.zoom);
   if(!reset&&id==='source')Object.assign(s,{panX:50,panY:50,zoom:100});
   if(id==='look'&&val==='badge'&&l.ink==='auto')l.ink='white';
   if(id==='look'&&layerKey==='clock'&&val==='badge'&&l.size>55)Object.assign(l,{size:27,shade:55})
  },options||reset?null:layerKey+id);
 };
 if(!options)el.oninput=()=>{el.nextElementSibling.value=fieldValue(id,+el.value);apply(false)};
 el.onchange=()=>apply(true);
 $('layerInputs').append(row);
 addFieldReset(row,el.id,label,()=>resetLayerValue(id,el,apply));
}
function layerFields(spec){
 const item=spec.layers[layerKey];
 $('layerFields').hidden=!item;
 $('layerBox').hidden=!item||$('layoutFrame').hidden;
 if(!item)return;
 $('lyricTools').hidden=layerKey!=='lyrics';
 if(layerKey==='lyrics'){
  $('lyricOnline').checked=state.lyricOnline;
  $('lyricNetease').checked=state.lyricNetease;
  $('lyricNetease').disabled=!state.lyricOnline;
  $('lyricPriority').value=state.lyricPriority;
  $('lyricPriority').disabled=!state.lyricOnline;
  $('lyricPriority').querySelector('[value="netease"]').disabled=!state.lyricNetease;
  $('lyricOrder').hidden=!state.lyricOnline;
  $('lyricOrder').textContent='联网顺序 · '+state.lyricOrder.join(' → ');
  $('lyricStatus').textContent=state.lyricStatus;
  $('lyricLoad').disabled=!state.lyricKey;
  $('lyricRetry').disabled=!state.lyricKey;
 }
 $('layerHide').textContent=layerKey.startsWith('sensor_')?'删除':'隐藏';
 const rect=layerRect(layerKey,spec);
 for(const [k,v] of Object.entries(rect))$('layerBox').style[k]=v+'%';
 const focus=layoutCrop();
 $('layerTitle').textContent=layerName(layerKey);
 $('layoutFocus').hidden=layerKey!=='media';
 frameTools(spec,item);
 $('layerCenter').disabled=focus?spec.panX===50&&spec.panY===50:item.x===50&&item.y===50;
 $('layerCenter').title=focus?'取景居中':'水平和垂直位置恢复到 50%';
 [...$('layoutFocus').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===+!focus));
 const visible=spec.order.filter(k=>spec.layers[k].on);
 $('layerFront').disabled=layerKey===visible.at(-1);
 $('layerBack').disabled=layerKey===visible[0];
 const sig=[selected,layerKey,item.look,focus,layerKey==='media'?JSON.stringify(layerMedia()):''].join('/');
 if(fieldSignature!==sig){
  fieldSignature=sig;
  $('layerInputs').replaceChildren();
  const input=(id,title,choices,min,max)=>layerInput(id,title,item[id]??spec[id],choices,min,max);
  if(layerKey==='media'){
   input('size','画框宽度',null,2,100);
   input('height','画框高度',null,2,100);
  }
  if(focus){
   input('source','素材',layerMedia());
   framingButtons();
   input('zoom','缩放',null,minZoom(spec),400);
   input('panX','水平取景');
   input('panY','垂直取景');
  }else{
   if(item.clear!==undefined)input('clear','卡片背景',{true:'去除暗底',false:'保留原底'});
   if(layerKey==='multi')input('native','内置时钟',{true:'跟随场景',false:'隐藏'});
   if(layerKey==='clock')input('look','时间样式',{badge:'小号悬浮',...layerFonts});
   if(layerKey==='date')input('look','日期格式',{short:'月 / 日',long:'年.月.日',weekday:'星期 + 月日'});
   if(isMusicLayer(layerKey))input('look','样式',musicLooks[layerKey]);
   if(layerKey==='lyrics'){
    input('scale','字号',null,70,145);
    input('offset','同步微调',null,-10000,10000);
   }
   if(layerKey.startsWith('sensor_')){
    sensorLabelField(item);
    input('look','显示方式',{stack:'名称在上',line:'单行显示',value:'仅数值和单位'});
    input('digits','小数位数',{auto:'自动',0:'整数',1:'1 位',2:'2 位',3:'3 位'});
   }
   const gauge=['cpu','gpu'].includes(layerKey);
   if(gauge){
    input('look','指示器',{badge:'小号悬浮',ring:'圆环',tick:'刻度环',bar:'横向条',steps:'分段条'});
    if(item.look!=='badge'){
     input('font','数字字体',layerFonts);
     input('palette','指示配色',Object.fromEntries(Object.entries(palettes).map(([k,v])=>[k,v[0]])));
    }
   }
   if(item.ink)input('ink',isMusicLayer(layerKey)?'颜色':'文字颜色',isMusicLayer(layerKey)?{...layerColors,auto:'封面取色'}:gauge&&item.look!=='badge'?{...layerColors,auto:'随指示器'}:layerColors);
   if(layerKey!=='media')input('size',item.look==='vertical'?'高度':'宽度',null,20,100);
   input('x','水平位置');
   input('y','垂直位置');
   if(item.shade!==undefined)input('shade','底色浓度');
  }
  input('opacity','不透明度',null,5,100);
 }
 if(focus){
  const minimum=minZoom(spec);
  $('layer-zoom').min=minimum;
  for(const b of $('frameFit').children){
   const active=b.dataset.fit==='cover'?spec.fit==='cover'&&spec.zoom===100:spec.zoom<=minimum&&(spec.fit==='contain'||minimum<100);
   b.setAttribute('aria-pressed',active)
  }
 }
 for(const el of $('layerInputs').querySelectorAll('input,select')){
  const id=el.id.slice(6);
  const val=id==='zoom'?Math.max(minZoom(spec),spec.zoom):item[id]??spec[id];
  if(el.type==='text'&&document.activeElement===el)continue;
  if(el.type==='range'&&el.matches(':active'))continue;
  el.value=String(val);
  if(el.type==='range'){
   el.nextElementSibling.value=fieldValue(id,val);
   el.disabled=(id==='x'&&rect.width===100)||(id==='y'&&rect.height===100);
  }
 }
}
function minZoom(spec){
 if(spec.fit==='contain')return 100;
 const aspect=state.aspect[spec.source]||state.videoAspects?.[spec.source]||(isScene(spec.source)?16/9:0);
 if(!aspect)return 1;
 const ratio=aspect*Math.round(4.8*spec.height)/Math.round(4.8*spec.layers.media.size);
 return Math.max(1,Math.floor(100*Math.min(ratio,1/ratio)+1e-7))
}
function framingButtons(){
 const fit=document.createElement('div');fit.id='frameFit';
 for(const [mode,label] of [['contain','完整显示'],['cover','铺满画框']]){
  const b=document.createElement('button');b.textContent=label;b.dataset.fit=mode;
  b.onclick=()=>modifyLayer(s=>Object.assign(s,{fit:mode,zoom:100,panX:50,panY:50}));
  fit.append(b)
 }
 $('layerInputs').append(fit)
}
function renderStyles(spec){
 const panel=$('stylePanel');
 panel.hidden=!spec.source||selected==='music';
 if(panel.hidden)return;
 $('saveStyle').disabled=!spec.layers.media.on;
 $('sceneLength').hidden=!isScene(selected);
 if(isScene(selected))$('sceneLength').textContent='场景循环 '+(state.loops?.[selected]?.seconds||5)+' 秒 · 调整时长';
 const entries=Object.entries(state.mediaTemplates||{}),list=$('savedStyles');
 $('customStyles').hidden=!entries.length;
 const sig=JSON.stringify(entries);
 if(list.dataset.items!==sig){
  const old=list.value;
  list.replaceChildren(...entries.map(([id,name])=>new Option(name,id)));
  if(state.mediaTemplates?.[old])list.value=old;
  list.dataset.items=sig
 }
 renderPresets(spec)
}
function renderPresets(spec){
 const group=$('layoutTemplates'),items=Object.entries(state.layoutPresets);
 const signature=JSON.stringify(items);
 if(group.dataset.items!==signature){
  group.dataset.items=signature;
  group.replaceChildren();
  for(const [id,entry] of items){
   const b=document.createElement('button');
   b.dataset.preset=id;b.textContent=entry.name;b.title=entry.description;
   b.onclick=()=>{
    rememberLayout();layerKey='media';layerMode='crop';
    post({action:'layout',editor,id:selected,preset:id})
   };
   group.append(b)
  }
 }
 const visible=spec.order.filter(k=>spec.layers[k].on);
 const matching=items.filter(([,entry])=>visible.length===Object.keys(entry.layers).length&&visible.every(k=>Object.hasOwn(entry.layers,k)));
 const exact=matching.find(([,entry])=>entry.height===spec.height&&visible.every(k=>equal(entry.layers[k],spec.layers[k])));
 const active=exact?.[0]||(matching.length===1?matching[0][0]:'');
 for(const b of group.children)b.setAttribute('aria-pressed',b.dataset.preset===active)
}
function initFrameTools(){
 const group=$('frameSwatches');
 for(const [name,color] of [['纯黑','#000000'],['深灰','#242831'],['靛蓝','#222454'],['松绿','#123e3a'],['米白','#eee9dc']]){
  const b=btn(name,'swatch','',()=>setCanvasColor(color));
  b.style.backgroundColor=color;b.dataset.color=color;group.append(b)
 }
 const picker=$('canvasColor');
 picker.oninput=()=>{if(performance.now()-layerLast>=75){layerLast=performance.now();setCanvasColor(picker.value)}};
 picker.onchange=()=>setCanvasColor(picker.value);
 for(const b of $('frameShortcuts').children)b.onclick=()=>{
  const strip=b.dataset.frame==='strip';
  modifyLayer((s,l)=>{
   Object.assign(l,{size:100,x:50,y:50});
   Object.assign(s,{height:strip?40:100,fit:'cover',zoom:Math.max(100,s.zoom)});
   if(strip)s.background='#000000'
  })
 }
}
function setCanvasColor(color){
 if(!editing()||layerKey!=='media'||layoutSpec().background===color)return;
 modifyLayer(s=>s.background=color,'canvasColor')
}
function frameTools(spec,item){
 const media=layerKey==='media';
 $('frameTools').hidden=!media;
 if(!media)return;
 const color=spec.background.toLowerCase();
 for(const b of $('frameSwatches').children)b.setAttribute('aria-pressed',b.dataset.color===color);
 if(document.activeElement!==$('canvasColor'))$('canvasColor').value=color;
 $('colorLabel').textContent=color.toUpperCase();
 for(const b of $('frameShortcuts').children){
  const strip=b.dataset.frame==='strip';
  b.setAttribute('aria-pressed',item.size===100&&spec.height===(strip?40:100)&&(!strip||item.y===50))
 }
}
function initStyles(){
 initFrameTools();
 $('sceneLength').onclick=()=>$('editLength').click();
 $('saveStyle').onclick=()=>{
  const page=selected;
  modal('保存为模板','<p>保存组件、样式、图层顺序、画框尺寸和底色。套用时保留目标页的素材、缩放与取景位置。</p><input id="templateName" maxlength="24" placeholder="输入模板名称" aria-label="模板名称"><p id="templateProblem" role="status"></p>',async()=>{
   const field=$('templateName'),name=field.value.trim(),problem=$('templateProblem');
   if(!name){problem.textContent='请输入模板名称';field.focus();return}
   const res=await post({action:'saveTemplate',editor,id:page,name},null,msg=>problem.textContent=msg);
   if(!res||field!==$('templateName'))return;
   $('modal').close();$('savedStyles').value=res.result;notify('模板已保存 · '+name);
  },'保存模板');
  $('templateName').focus();
  $('templateName').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('ok').click()}}
 };
 $('useStyle').onclick=()=>{
  const template=$('savedStyles').value;
  if(!template)return;
  rememberLayout();layerKey='media';layerMode='crop';
  post({action:'layout',editor,id:selected,template},'已套用模板，可撤销')
 };
 $('deleteStyle').onclick=()=>{
  const template=$('savedStyles').value;
  if(!template)return;
  modal('删除模板？','<p>删除「<strong id="removedName"></strong>」后，已经套用该模板的页面保持不变。</p>',()=>{
   $('modal').close();return post({action:'deleteTemplate',template},'已删除模板')
  },'删除模板');
  $('removedName').textContent=state.mediaTemplates[template]
 }
}
function layoutView(){
 const spec=layoutSpec(),active=inLayout(),frame=$('layoutFrame');
 const edit=editing(),multi=selected==='multi'&&!edit;
 $('layoutOpen').hidden=edit;$('layoutOpen').disabled=!!pending;
 $('layoutOpen').textContent=state.layoutEditors[selected]&&!edit?'接手编辑':'编辑布局';
 $('editActions').hidden=!edit;
 $('layoutSave').disabled=$('layoutCancel').disabled=!!pending;
 $('layoutPane').hidden=!edit;
 $('priorLayout').hidden=!state.priorLayouts.includes(selected);
 $('overview').hidden=!active||edit||multi;
 frame.classList.toggle('editable',edit);
 if(!edit){$('layerBox').hidden=true;layerDrag=null;layerPage=''}
 if(!active){
  wallStream(frame,null);$('layerBox').hidden=true;layerPage='';layerDrag=null;return false
 }
 document.body.dataset.page=selected;
 if(edit&&layerPage!==selected){
  layerPage=selected;layerKey=layerPrimary();layerMode='crop';layerDrag=null;
 }
 if(!multi){scenePin=null;demoEvent='';demoPage=0}
 $('previewLabel').textContent=edit?'编辑布局':'屏幕预览';
 $('glass').pause();
 for(const k of ['face','glass','strip','backToLive','multiFrame','classic','scenes'])$(k).hidden=true;
 wallView(false);
 if(multi){
  $('scenes').hidden=false;sceneUI();
  if(scenePin!==null){
   wallStream(frame,null);$('multiFrame').hidden=false;showDemo();return true
  }
 }
 const show=state.mode===selected&&!document.hidden&&!state.sleeping&&!exiting&&!$('wallDialog').open;
 wallStream(frame,show?'/wall/live?id='+selected:null);
 const visible=spec.order.filter(k=>spec.layers[k].on).reverse();
 if(!edit){
  if(!multi)overview(spec,visible);
  return true
 }
 if(!visible.includes(layerKey))layerKey=visible[0]||'';
 const isMusic=selected==='music';
 $('musicDesign').hidden=!isMusic;
 if(isMusic){
  const player={qq:'QQ 音乐',netease:'网易云音乐'}[state.musicPlayer];
  $('musicPlayer').textContent=state.lyricKey?(player||'其他播放器')+(state.musicPlaying?' · 播放中':' · 已暂停'):'等待播放';
  for(const b of $('musicStyles').children)b.setAttribute('aria-pressed',(b.dataset.lyrics==='on')===spec.layers.lyrics.on);
 }
 renderStyles(spec);
 $('layoutUndo').disabled=!layoutHistory.get(selected)?.length;
 const sig=JSON.stringify([selected,visible,visible.map(layerName),layerKey,state.pages,spec.source]);
 if(sig!==listSignature){
  listSignature=sig;
  $('layerList').replaceChildren();
  const keys=isMusic?spec.order.filter(k=>spec.layers[k].on||isMusicLayer(k)).reverse():visible;
  for(const k of keys){
   const b=document.createElement('button'),on=spec.layers[k].on;
   b.textContent=layerName(k);b.dataset.layer=k;b.setAttribute('aria-pressed',k===layerKey);
   b.onclick=()=>on?layerSelect(k):toggleMusic(k,true);
   if(isMusic&&isMusicLayer(k)){
    const row=document.createElement('div'),toggle=document.createElement('button');
    row.className='musicLayer';row.dataset.visible=on;
    toggle.dataset.toggle=k;toggle.innerHTML=icon(on?'eye':'eyeOff');
    toggle.title=(on?'隐藏':'显示')+layerName(k);
    toggle.setAttribute('aria-label',toggle.title);
    toggle.onclick=()=>toggleMusic(k,!on);
    row.append(b,toggle);$('layerList').append(row);
   }else $('layerList').append(b);
  }
  const add=$('layerAdd');
  add.replaceChildren(new Option('＋ 添加组件',''));
  const musicGroup=document.createElement('optgroup');musicGroup.label='音乐组件';
  for(const k of spec.order)if(k!=='media'&&!spec.layers[k].on){
   const option=new Option(layerName(k),k);
   if(isMusicLayer(k))musicGroup.append(option);else add.add(option)
  }
  if(musicGroup.children.length)add.insertBefore(musicGroup,add.children[1]||null);
  if(!spec.layers.media.on){
   const group=document.createElement('optgroup');group.label='页面库素材';
   for(const [id,name] of Object.entries(layerMedia()))group.append(new Option(name,id));
   if(group.children.length)add.append(group);
  }
  add.disabled=add.options.length===1;
 }
 $('layoutNote').textContent=isMusic?'点眼睛显隐 · 两版分别保存位置和大小':state.legacy?.includes(spec.source)?'旧图片只保留了中间区域。重新导入原图即可重新取景。':visible.length?'图层从前到后排列 · 点击名称编辑':'暂无可见图层，添加组件即可显示。';
 layerFields(spec);
 return true;
}
function moveLayer(s,k,front){
 s.order=s.order.filter(x=>x!==k);
 if(front)s.order.push(k);else s.order.unshift(k);
}
function initLayout(){
 initStyles();
 initSensors();
 for(const b of $('musicStyles').children)b.onclick=()=>toggleMusic('lyrics',b.dataset.lyrics==='on');
 $('lyricPriority').onchange=e=>post({action:'lyricPriority',priority:e.target.value});
 $('lyricNetease').onchange=e=>post({action:'lyricNetease',enabled:e.target.checked});
 $('lyricOnline').onchange=e=>post({action:'lyricOnline',enabled:e.target.checked});
 $('lyricRetry').onclick=()=>post({action:'lyricRetry'});
 $('lyricLoad').onclick=()=>{
  $('lyricFile').dataset.song=state.lyricKey;
  $('lyricFile').click()
 };
 $('lyricFile').onchange=e=>{
  const file=e.target.files[0],key=e.target.dataset.song;e.target.value='';
  if(!file)return;
  if(file.size>524288)return notify('请选择不超过 512 KB 的 LRC 文件');
  const reader=new FileReader();
  reader.onload=()=>post({action:'lyricFile',key,content:reader.result.split(',')[1]},'已为当前歌曲保存本地歌词');
  reader.onerror=()=>notify('歌词文件读取失败');
  reader.readAsDataURL(file);
 };
 initEditor();
 $('layoutUndo').onclick=()=>{
  const item=layoutHistory.get(selected)?.pop();
  if(item){undoStamp=0;previewLayout(item.spec)}
 };
 $('layerAdd').onchange=e=>{
  const key=e.target.value;e.target.value='';
  if(!key)return;
  if(selected==='music'&&isMusicLayer(key)){toggleMusic(key,true);return}
  const media=!!layerMedia()[key];
  layerKey=media?'media':key;layerMode='crop';
  modifyLayer((s,l)=>{
   l.on=true;
   if(media&&s.source!==key)Object.assign(s,{source:key,height:100,panX:50,panY:50,zoom:100});
   if(media)s.layers.aura.on=false;
   if(key==='aura'&&s.layers.media.on)l.opacity=45;
   moveLayer(s,layerKey,!media&&(key!=='aura'||s.layers.media.on))
  });
 };
 $('layerHide').onclick=()=>modifyLayer((s,l)=>{
  if(layerKey.startsWith('sensor_')){
   delete s.layers[layerKey];s.order=s.order.filter(k=>k!==layerKey);
  }else if(selected==='music'&&isMusicLayer(layerKey))showMusicLayer(s,layerKey,false);
  else l.on=false;
 });
 $('layerCenter').onclick=()=>modifyLayer((s,l)=>{
  if(layoutCrop())Object.assign(s,{panX:50,panY:50});else Object.assign(l,{x:50,y:50})
 });
 $('layerFront').onclick=()=>modifyLayer(s=>moveLayer(s,layerKey,true));
 $('layerBack').onclick=()=>modifyLayer(s=>moveLayer(s,layerKey,false));
 [...$('layoutFocus').children].forEach((b,i)=>b.onclick=()=>{layerMode=i?'move':'crop';render()});
 const frame=$('layoutFrame');
 frame.onerror=()=>{if(frame.hasAttribute('src'))frame.removeAttribute('src')};
 frame.onpointerdown=e=>{
  if(!editing()||!e.isPrimary||e.button!==0)return;
  const s=layoutSpec(),bounds=frame.getBoundingClientRect();
  const x=(e.clientX-bounds.left)*100/bounds.width,y=(e.clientY-bounds.top)*100/bounds.height;
  const hit=s.order.slice().reverse().find(k=>{
   const r=layerRect(k,s);
   if(k==='songProgress'&&s.layers[k].look==='ring'){
    const disc=s.layers.disc,dx=Math.abs(x-r.left-r.width/2),dy=Math.abs(y-r.top-r.height/2);
    if(disc.on&&['square','rounded'].includes(disc.look)){
     const radius=r.width*(disc.look==='rounded' ? .16 : .015);
     const corner=r.width*.48-radius;
     const a=dx-corner,b=dy-corner;
     const distance=Math.hypot(Math.max(a,0),Math.max(b,0))+Math.min(Math.max(a,b),0)-radius;
     if(Math.abs(distance)>Math.max(1.1,r.width*.03))return false;
    }else if(Math.abs(Math.hypot(dx,dy)-r.width*.47)>Math.max(2,r.width*.05))return false
   }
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
  const ratio=(state.aspect[d.s.source]||state.videoAspects?.[d.s.source]||16/9)*Math.round(4.8*d.s.height)/Math.round(4.8*d.s.layers.media.size);
  const scale=Math.max(Math.min(1,1/ratio),(d.s.fit==='cover'?Math.max(1,1/ratio):Math.min(1,1/ratio))*d.s.zoom/100);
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
  if(!layerKey||!editing()||e.ctrlKey||!e.deltaY)return;
  e.preventDefault();
  const delta=Math.sign(e.deltaY);
  modifyLayer((s,l)=>{
   if(layoutCrop())s.zoom=Math.max(minZoom(s),Math.min(400,Math.max(minZoom(s),s.zoom)-delta*5));
   else if(layerKey==='media'){
    const factor=Math.max(2/l.size,2/s.height,Math.min(100/l.size,100/s.height,1-delta*.04));
    l.size=Math.round(l.size*factor);s.height=Math.round(s.height*factor);
   }else l.size=Math.max(20,Math.min(100,l.size-delta*2));
  },layerKey+'wheel');
 },{passive:false});
}

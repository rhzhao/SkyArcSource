"use strict"
const editQuery=new URLSearchParams(location.search)
const editing=editQuery.has('edit')?editQuery.get('edit')==='1':
 document.documentElement.dataset.edit==='1'||/\/(?:editor\/?|SkyArc-Editor.html)$/.test(location.pathname)
if(editing)document.documentElement.classList.add('editing')
const Editor=(()=>{
 const edits=new Map(),original=new Map(),tiles=new Map(),history=[],future=[]
 const brushes={
  raise:['抬高','沿山坡拖动可堆起丘陵，抬高浅水区可延伸陆地。'],
  lower:['下挖','下挖沟谷。床面低于当地水位时，海湾或湖泊会向陆地延伸。'],
  ridge:['山脊','沿山势拖出尖锐的脊线。缩小半径，叠画短笔触可细化分岔。'],
  smooth:['平滑','按周围 5 × 5 个采样点柔化坡面，重复绘制可消除突变。'],
  level:['定高','设置目标高度后拖动，边缘柔和过渡。海面为 0 米，湖面为 738 或 1,264 米。'],
  restore:['还原','擦除笔刷范围内的地形改动，保留规划区。']
 }
 let mode='terrain',tool='pan',brush='raise',space=false,compare=false,cursor=null,gesture=null
 let dirty=null,protection=null,saveTimer,messageTimer,storageKey,notice='',project='群山与海湾'
 let zones=[],draft=null,selected=-1,preview={total:0,result:[],status:[]},ready=false
 const number=n=>n.toLocaleString('zh-CN')
 const copy=o=>JSON.parse(JSON.stringify(o))
 const radius=()=>Math.round(24*60**((+$('radius').value-3)/97))
 const strength=()=>Math.round((+$('amount').value)**2*.026+1)/2
 const active=()=>tool!=='pan'&&!space&&!compare&&!measuring
 const pressed=(e,on)=>e.setAttribute('aria-pressed',String(on))
 const current=()=>zones[selected]||draft
 const shortArea=a=>a>=1000000?(a/1e6).toFixed(2)+' km²':number(Math.round(a))+' m²'
 const localPoint=p=>world(...p).map(v=>clamp(Math.round(v),-edge,edge))
 const compact=()=>matchMedia('(max-width:900px),(max-height:530px)').matches
 const ask=(title,body,yes)=>{
  const d=$('edDialog')
  $('dlgTitle').textContent=title;$('dlgBody').textContent=body;$('dlgNo').hidden=!yes
  $('dlgYes').onclick=()=>{d.close();if(yes)yes()}
  $('dlgNo').onclick=()=>d.close()
  d.showModal()
 }
 function say(message,delay=2900){
  clearTimeout(messageTimer);notice=message;hint()
  messageTimer=setTimeout(()=>{notice='';hint()},delay)
 }
 function hint(){
  const drawing=mode==='zones'&&selected<0&&draft?.points.length>0&&!compare
  $('finishBar').hidden=!drawing;$('edHint').classList.toggle('up',drawing)
  $('finishZone').disabled=!drawing||draft.points.length<3
  $('edHint').textContent=notice||(compare?'正在查看原图 · 再点「原图」返回编辑':
    tool==='pick'?'点选地面或水底吸取海拔':
    drawing?draft.points.length+' 个点 · '+(draft.points.length<3?'至少需要 3 个点':shortArea(Plan.area(draft.points))+' · 点首点闭合'):
    mode==='zones'&&active()?(selected>=0?'拖动白点修改边界 · 拉动中点添加转角':'在地图上逐点描出新区边界'):
    active()?brushes[brush][0]+' · 半径 '+radius()+' m'+(k*radius()<3?' · 放大后更容易精细绘制':''):
    (edits.size+zones.length===0?'拖动平移 · 选择笔刷或城区规划开始编辑':''))
 }
 function controls(){
  pressed($('moveTool'),tool==='pan'||space);pressed($('paintTool'),tool==='paint'&&!space)
  pressed($('pickHeight'),tool==='pick');pressed($('comparePlan'),compare)
  $('paintLabel').textContent=mode==='zones'?(selected<0?'描边':'边界'):brushes[brush][0]
  $('undoPlan').disabled=compare||!history.length&&!draft.points.length
  $('redoPlan').disabled=compare||!future.length||!!draft.points.length
  el.classList.toggle('editActive',active())
  $('counts').textContent=number(edits.size)+' 个高程点　'+zones.length+' 个分区　'+number(preview.total)+' 栋'
  hint();render()
 }
 function switchTool(next){
  notice='';clearTimeout(messageTimer)
  if(compare)toggleCompare()
  if(next!=='pan'){closeInfo();drawer(false)}
  tool=next;cursor=null;controls()
 }
 const pan=()=>switchTool('pan')
 function tab(next){
  if(next!=='zones'&&draft.points.length){say('请先完成或取消当前范围');return}
  mode=next
  $('terrainTools').hidden=mode!=='terrain';$('zoneTools').hidden=mode!=='zones'
  pressed($('terrainMode'),mode==='terrain');pressed($('zoneMode'),mode==='zones')
  if(compact())$('studio').classList.remove('folded')
  document.querySelector('.studioScroll').scrollTop=0
  switchTool('paint');form()
 }
 function meters(){
  $('radiusText').textContent=number(radius())+' m'
  $('amountText').textContent=brush==='smooth'?$('amount').value+'%':strength()+' m'
  $('amountRow').hidden=brush==='level'||brush==='restore'
  $('altRow').hidden=$('waterQuick').hidden=brush!=='level'
  $('localRow').hidden=brush!=='level'
  $('heightUnit').textContent=$('relativeWater').checked?'相对水面（米）':'目标海拔（米）'
  $('brushHelp').textContent=(brush==='level'&&$('relativeWater').checked?'沿东部河谷拖动，按当地水位开挖。负值挖河床，正值筑岸。水体类型由流域决定。':brushes[brush][1])+' 地基保护始终生效。'
  for(const b of $('brushes').children)pressed(b,b.dataset.brush===brush)
  hint();render()
 }
 function chooseBrush(id){brush=id;switchTool('paint');meters()}
 function record(action){
  history.push(action);future.length=0
  let size=0
  for(let i=history.length-1;i>=0;i--){
   size+=history[i].changes?.length||0
   if(history.length-i>50||size>1100000&&i<history.length-1){history.splice(0,i+1);break}
  }
  changed()
 }
 function editZones(fn){
  if(compare)toggleCompare()
  const before=copy(zones),old=selected
  fn()
  record({before,old,after:copy(zones),next:selected})
 }
 function undo(forward){
  if(compare||gesture)return
  if(draft.points.length){if(!forward)pop();return}
  const from=forward?future:history,to=forward?history:future,a=from.pop()
  if(!a)return
  if(a.changes)for(const [i,v,w] of a.changes)setHeight(i,forward?w:v)
  if(a.before){zones=copy(forward?a.after:a.before);selected=forward?a.next:a.old;draft=newDraft()}
  if(a.name){project=a.name[+forward];$('projectName').value=project}
  to.push(a);changed()
 }
 function changed(){
  flush();preview=Plan.generate(grid,zones)
  form();controls();saveLater()
 }
 function documentData(){return Plan.pack(data.base,project,edits,zones)}
 function saved(s,warn=false){$('saved').textContent=s;$('saved').classList.toggle('warn',warn)}
 function saveLater(){
  saved('保存中…');clearTimeout(saveTimer)
  saveTimer=setTimeout(save,420)
 }
 function save(){
  clearTimeout(saveTimer);saveTimer=null
  try{
   localStorage.setItem(storageKey,JSON.stringify(documentData()))
   saved('草稿已保存')
  }catch{saved('请导出备份',true)}
 }
 function replaceProject(incoming,auto=false){
  if(compare)toggleCompare()
  const changes=[],before=zones,old=selected
  for(const [i,q] of edits)if(!incoming.edits.has(i))changes.push([i,q,original.get(i)])
  for(const [i,q] of incoming.edits)if(q!==Plan.bed(grid,i))changes.push([i,Plan.bed(grid,i),q])
  for(const [i,,q] of changes)setHeight(i,q)
  zones=incoming.zones;selected=-1;draft=newDraft()
  const name=[project,incoming.name]
  project=incoming.name;$('projectName').value=project
  if(auto){flush();preview=Plan.generate(grid,zones);form();controls();saved('草稿已恢复')}
  else record({changes,before,old,after:copy(zones),next:-1,name})
 }
 async function load(file){
  if(!file)return
  try{
   if(file.size>16*1024**2)throw Error('文件超过 16 MB')
   const incoming=Plan.validate(JSON.parse(await file.text()),data.base,grid)
   const done=()=>{replaceProject(incoming);pan();fitPlan();say('已导入 '+zones.length+' 个分区、'+number(edits.size)+' 个高程点')}
   if(edits.size||zones.length||draft.points.length)ask('载入「'+incoming.name+'」','将替换本页草稿。已完成的修改可以撤销恢复，未闭合的边界会清除。',done)
   else done()
  }catch(e){ask('无法载入方案',e.message)}
 }
 function exportPlan(){
  if(draft.points.length){say('还有未闭合的区域，请先点击「完成范围」');return}
  if(gesture)return
  const doc=documentData()
  try{Plan.validate(doc,data.base,grid)}catch(e){ask('请检查方案',e.message);return}
  const blob=new Blob([JSON.stringify(doc)],{type:'application/json'})
  const a=document.createElement('a')
  a.href=URL.createObjectURL(blob)
  a.download='SkyArc-'+project.replace(/[^\p{L}\p{N}._-]+/gu,'-')+'.json'
  document.body.append(a);a.click();a.remove()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
  save();say('已生成 JSON · '+number(edits.size)+' 个高程点 · '+zones.length+' 个分区')
 }
 function fit(bounds,pad=1.35){
  const [a,b,c,d]=bounds;cx=(a+c)/2;cz=(b+d)/2
  k=Math.min(W/Math.max(340,c-a),H/Math.max(340,d-b))/pad;constrain();closeInfo();render()
 }
 function fitPlan(){
  const bb=Plan.bounds(zones.flatMap(z=>z.points))
  for(const i of edits.keys()){
   const [x,z]=Plan.coord(i)
   bb[0]=Math.min(bb[0],x);bb[1]=Math.min(bb[1],z);bb[2]=Math.max(bb[2],x);bb[3]=Math.max(bb[3],z)
  }
  if(bb[0]<=bb[2])fit(bb)
 }
 function mark(i,delta=0){
  const x=i%N,z=Math.floor(i/N)
  if(!dirty)dirty=[x,z,x,z]
  else{dirty[0]=Math.min(dirty[0],x);dirty[1]=Math.min(dirty[1],z);dirty[2]=Math.max(dirty[2],x);dirty[3]=Math.max(dirty[3],z)}
  for(let a=Math.max(0,(x-1)>>6);a<=Math.min(47,x>>6);a++)
   for(let b=Math.max(0,(z-1)>>6);b<=Math.min(47,z>>6);b++){
    const key=a+b*48,t=tiles.get(key)||{count:0}
    t.count+=delta;t.path=null
    if(t.count)tiles.set(key,t);else tiles.delete(key)
   }
 }
 function flush(){if(dirty){repaint(...dirty);dirty=null}}
 function setHeight(i,q){
  const old=Plan.bed(grid,i)
  if(old===q)return
  const was=edits.has(i),source=original.get(i)??old
  if(source===q){edits.delete(i);original.delete(i)}
  else{original.set(i,source);edits.set(i,q)}
  Plan.set(grid,i,q);mark(i,Number(edits.has(i))-Number(was))
 }
 function toggleCompare(){
  if(gesture)return
  compare=!compare
  for(const [i,q] of compare?original:edits){Plan.set(grid,i,q);mark(i)}
  $('terrainTools').inert=$('zoneTools').inert=compare
  flush();closeInfo();controls()
 }
 function stamp(x,z){
  const r=radius(),g=gesture
  const left=Math.max(0,Math.floor((x-r+edge)/16)),right=Math.min(N-1,Math.ceil((x+r+edge)/16))
  const top=Math.max(0,Math.floor((z-r+edge)/16)),bottom=Math.min(N-1,Math.ceil((z+r+edge)/16))
  const elevQ=i=>g.start.get(i)?.q??Plan.bed(grid,i)
  const target=Math.round((clamp(+$('altitude').value,-300,4500)+512)*8)
  const amount=strength()*8,smooth=+$('amount').value/100
  for(let b=top;b<=bottom;b++)for(let a=left;a<=right;a++){
   const i=b*N+a,t=Math.hypot(a*16-edge-x,b*16-edge-z)/r
   if(t>=1)continue
   if(Plan.fixed(grid,i)){g.lock=true;continue}
   if(!edits.has(i)&&edits.size>=Plan.limit){g.max=true;continue}
   let v=g.start.get(i)
   if(v&&t>=v.t)continue
   if(!v){v={q:Plan.bed(grid,i),source:original.get(i)??Plan.bed(grid,i)};g.start.set(i,v)}
   v.t=t
   const f=1-t*t*(3-2*t)
   let q=v.q
   if(brush==='smooth'){
    if(v.avg==null){
     let weight=0,total=0
     for(let m=-2;m<=2;m++)for(let n=-2;n<=2;n++){
      const w=(3-Math.abs(n))*(3-Math.abs(m))
      total+=w*elevQ(clamp(b+m,0,N-1)*N+clamp(a+n,0,N-1));weight+=w
     }
     v.avg=total/weight
    }
    q+=(v.avg-q)*f*smooth
   }else if(brush==='ridge')q+=amount*1.8*(1-t)**1.65
   else if(brush==='level')q+=(target+($('relativeWater').checked?8*Plan.level(grid,i):0)-q)*Math.min(1,f*2.5)
   else if(brush==='restore')q=v.source
   else q+=amount*f*(brush==='lower'?-1:1)
   setHeight(i,clamp(Math.round(q),1696,40096))
  }
 }
 function strokeTo(x,z){
  const [a,b]=gesture.last,len=Math.hypot(x-a,z-b),n=Math.max(1,Math.ceil(len/(radius()*.32)))
  for(let j=1;j<=n;j++)stamp(a+(x-a)*j/n,b+(z-b)*j/n)
  gesture.last=[x,z];render()
 }
 function endStroke(g,commit){
  const changes=[]
  for(const [i,{q}] of g.start){
   const current=Plan.bed(grid,i)
   if(current===q)continue
   if(commit)changes.push([i,q,current]);else setHeight(i,q)
  }
  if(changes.length)record({changes})
  else flush()
  if(!commit)return
  if(g.max)say('本方案已达到 75 万个高程点上限，请先导出')
  else if(g.lock&&!changes.length)say('这里是保护区，无法修改地形')
  else if(!changes.length)say('没有高程变化，试试其他位置或力度')
 }
 function newDraft(t=Plan.kinds[0]){
  return {name:t.title+' '+(zones.length+1),kind:t.id,min:t.min,max:t.max,density:65,angle:0,points:[]}
 }
 function summary(){
  const zone=current(),a=zone.points,s=preview.status[selected]
  $('zoneSummary').textContent=selected>=0?
   shortArea(Plan.area(a))+' · '+(zone.kind==='park'?'保留空地':number(preview.result[selected].length)+' 栋 · 坡地 '+number(s.hillside)+' 栋 · 跳过 '+number(s.skipped)+' 处'+(s.limited?' · 数量已限制':'')):
   (a.length?a.length+' 个边界点 · '+shortArea(Plan.area(a)):'')
  $('zoneHelp').textContent=zone.kind==='park'?'此范围不再新增楼栋，已有建筑保留。后画的分区优先。':
   selected>=0?'可拖动白点，拉动中点可加拐角。坡地自动加设台基，水面与已建区域留空。':
   '选类别，逐点描边，再点「完成范围」。分区可重叠，后画的优先。支持坡地，自动避开水面与已有设施。'
 }
 function dot(t){
  const d=document.createElement('i');d.className='dot';d.style.setProperty('--swatch',t.color);return d
 }
 function form(){
  const zone=current()
  $('zoneHeading').textContent=selected>=0?'编辑分区':'规划新区'
  $('zoneName').value=zone.name;$('lotControls').hidden=zone.kind==='park'
  for(const b of $('kinds').children)pressed(b,b.dataset.kind===zone.kind)
  $('lowFloor').value=zone.min;$('highFloor').value=zone.max
  $('density').value=zone.density;$('angle').value=zone.angle;sliderText()
  $('removeZone').hidden=selected<0
  summary()
  const list=$('zoneList')
  list.replaceChildren()
  zones.forEach((z,i)=>{
   const b=document.createElement('button'),txt=document.createElement('span'),num=document.createElement('small')
   b.dataset.zone=i;txt.textContent=z.name;num.textContent=z.kind==='park'?'留白':number(preview.result[i].length)+' 栋'
   b.append(dot(Plan.kind(z.kind)),txt,num);b.title=z.name+' · '+Plan.kind(z.kind).title
   pressed(b,i===selected)
   b.onclick=()=>{if(selectZone(i))fit(Plan.bounds(z.points),1.75)}
   list.append(b)
  })
 }
 function selectZone(i){
  if(draft.points.length){say('请先完成或取消正在绘制的区域');return false}
  selected=i;form();switchTool('paint');document.querySelector('.studioScroll').scrollTop=0
  return true
 }
 function nextZone(){
  if(draft.points.length){say('请先完成或取消正在绘制的区域');return}
  draft=newDraft(Plan.kind(current().kind));selectZone(-1)
 }
 function updateZone(patch){
  const z=current()
  if(Object.keys(patch).every(key=>z[key]===patch[key])){form();return}
  if(selected<0){Object.assign(draft,patch);form();controls()}
  else editZones(()=>Object.assign(z,patch))
 }
 function kindClick(t){
  const z=current(),changes={kind:t.id,min:t.min,max:t.max}
  if(z.name===Plan.kind(z.kind).title+' '+(selected<0?zones.length+1:selected+1))changes.name=t.title+' '+(selected<0?zones.length+1:selected+1)
  updateZone(changes);switchTool('paint')
 }
 function sliderText(){
  $('densityText').textContent=$('density').value+'%'
  $('angleText').textContent=$('angle').value+'°'
 }
 function pop(){draft.points.pop();summary();controls()}
 function totalPoints(){return zones.reduce((n,z)=>n+z.points.length,0)}
 function finish(){
  if(compare||selected>=0)return
  if(zones.length>=128){say('当前方案已达 128 个分区上限');return}
  if(!Plan.valid(draft.points)){say('边界不能交叉，面积至少 400 m²，相邻点至少间隔 2 米',4300);return}
  editZones(()=>{zones.push(draft);selected=zones.length-1;draft=newDraft()})
  const n=preview.result[selected].length
  say(current().kind==='park'?'已保留该范围':n?'已规划 '+number(n)+' 栋 · 点「＋ 新分区」继续':'暂无合适地块，请扩大范围或选择平坦地形',3500)
 }
 const mid=([a,b],[c,d])=>[(a+c)/2,(b+d)/2]
 const near=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1])
 function handle(p,points,threshold){
  const px=points.map(q=>at(...q))
  const point=px.findIndex(q=>near(p,q)<threshold)
  if(point>=0)return {i:point,add:false}
  const index=px.findIndex((a,i)=>{
   const b=px[(i+1)%px.length]
   return near(a,b)>threshold*2.6&&near(p,mid(a,b))<threshold
  })
  if(index>=0)return {i:index+1,add:true}
 }
 function begin(p,e){
  if(!active()||e.button!==0)return false
  clearTimeout(messageTimer);notice='';closeInfo()
  const xz=world(...p)
  if(!inside(...xz)){say('请在地图边界内编辑');return true}
  const threshold=e.pointerType==='touch'?19:10
  if(tool==='pick')gesture={type:'pick'}
  else if(mode==='terrain'){
   gesture={type:'brush',start:new Map(),last:xz}
   strokeTo(...xz)
  }else if(selected>=0){
   const points=current().points,h=handle(p,points,threshold)
   if(h){
    if(h.add&&(points.length>=192||totalPoints()>=4096)){say('边界点数量已达上限');return true}
    const temp=copy(points)
    if(h.add)temp.splice(h.i,0,localPoint(p))
    gesture={type:'vertex',temp,index:h.i,from:p}
   }else gesture={type:'select',from:p}
  }else gesture={type:'point',from:p,threshold}
  hint();return true
 }
 function drag(p){
  if(!gesture)return
  const [x,z]=world(...p)
  if(gesture.type==='brush')strokeTo(clamp(x,-edge,edge),clamp(z,-edge,edge))
  if(gesture.type==='vertex'){gesture.temp[gesture.index]=localPoint(p);render()}
 }
 function end(p,commit){
  if(!gesture)return
  const g=gesture
  if(commit&&g.type==='brush')drag(p)
  gesture=null;cursor=null;render()
  if(g.type==='brush'){endStroke(g,commit);return}
  if(!commit)return
  const [x,z]=localPoint(p)
  if(g.type==='pick'){
   $('relativeWater').checked=false;$('altitude').value=Plan.baseOf(grid,Plan.index(x,z));chooseBrush('level')
   say('已吸取 '+$('altitude').value+' m · 定高笔刷已开启')
  }else if(g.type==='point'){
   if(draft.points.length>=3&&near(at(...draft.points[0]),p)<g.threshold+3){finish();return}
   if(draft.points.length>=192||totalPoints()+draft.points.length>=4096){say('边界点数量已达上限');return}
   if(draft.points.some(q=>near(q,[x,z])<2)){say('相邻的点至少相距 2 米');return}
   draft.points.push([x,z]);summary();controls()
  }else if(g.type==='vertex'){
   if(near(p,g.from)<1)return
   g.temp[g.index]=[x,z]
   if(Plan.valid(g.temp))updateZone({points:g.temp})
   else say('边界交叉或太小，已恢复原状')
  }else{
   const i=zones.map(t=>Plan.inside(t.points,x,z)).lastIndexOf(true)
   if(i>=0)selectZone(i)
   else say('点「＋ 新分区」可开始绘制下一块范围')
  }
 }
 function hover(p,e){
  if(!ready||!active())return
  cursor=e.pointerType==='touch'&&!gesture?null:p;render()
 }
 function changedTile(i){return !compare&&tiles.has(i)}
 function shorePath(x,z){
  const p=new Path2D()
  const triangle=(a,b,c)=>{
   if(!((wet(a)>0)!==(wet(b)>0)||(wet(a)>0)!==(wet(c)>0)))return
   let first=true
   for(const [m,n] of [[a,b],[b,c],[c,a]]){
    if(Boolean(wet(m))===Boolean(wet(n)))continue
    const h=Plan.baseOf(grid,m)-Plan.level(grid,m),f=h/(h-(Plan.baseOf(grid,n)-Plan.level(grid,n)))
    const [u,v]=Plan.coord(m),[s,t]=Plan.coord(n)
    p[first?'moveTo':'lineTo'](u+(s-u)*f,v+(t-v)*f);first=false
   }
  }
  const start=Plan.index(x,z)
  for(let a=0;a<64;a++)for(let b=0;b<64;b++){
   const i=start+a+b*N
   triangle(i,i+1,i+N);triangle(i+1,i+N+1,i+N)
  }
  return p
 }
 function drawShore(){
  if(compare)return
  for(const [id,t] of tiles){
   const x=id%48*1024-edge,z=Math.floor(id/48)*1024-edge
   if(!visible(x+512,z+512,512))continue
   t.path??=shorePath(x,z);line(t.path,'#fcf1c5d0',2.6/k);line(t.path,'#106c77de',1.15/k)
  }
 }
 function showLock(){
  if(!protection){
   // Pool four samples to a pixel so the overlay stays small on iOS.
   protection=raster(1536)
   const g=protection.getContext('2d'),pixels=g.createImageData(1536,1536)
   for(let i=0;i<1536**2;i++){
    const u=(i%1536)*2+Math.floor(i/1536)*N*2
    if(Plan.fixed(grid,u)||Plan.fixed(grid,u+1)||Plan.fixed(grid,u+N)||Plan.fixed(grid,u+N+1)){
     pixels.data.set([199,47,32,97],4*i)
    }
   }
   g.putImageData(pixels,0,0)
  }
  ctx.drawImage(protection,...at(-edge,-edge),span*k,span*k)
 }
 function handleDot(p,color,small=false){
  ctx.beginPath();ctx.arc(...p,small?3.5:5.6,0,Math.PI*2)
  ctx.fillStyle=small?color:'#fff';ctx.fill()
  ctx.lineWidth=small?1.3:2;ctx.strokeStyle=small?'white':color;ctx.stroke()
 }
 function region(zone,i){
  const modifying=mode==='zones'&&i===selected,building=modifying&&gesture?.type==='vertex'
  const open=i===-1,color=Plan.kind(zone.kind).color
  const pts=(building?gesture.temp:zone.points).map(q=>at(...q))
  if(!pts.length)return
  const p=path(pts.flat(),!open)
  ctx.save()
  if(open&&cursor&&active())p.lineTo(...cursor)
  if(open)ctx.setLineDash([6,4])
  fill(p,color+(modifying?'42':'31'))
  line(p,'#ffffffd4',modifying?4.8:3.3);line(p,color,modifying?2.7:1.8);ctx.setLineDash([])
  if(!open&&!building){
   const roofs=new Path2D()
   for(const q of preview.result[i]){
    if(!visible(q.x,q.z,q.radius))continue
    const [x,y]=at(q.x,q.z),w=q.w*k/2,d=q.d*k/2,c=Math.cos(q.yaw),s=Math.sin(q.yaw)
    if(w<.65)roofs.rect(x-.6,y-.6,1.2,1.2)
    else{
     roofs.moveTo(x-c*w+s*d,y-s*w-c*d);roofs.lineTo(x+c*w+s*d,y+s*w-c*d)
     roofs.lineTo(x+c*w-s*d,y+s*w+c*d);roofs.lineTo(x-c*w-s*d,y-s*w+c*d);roofs.closePath()
    }
   }
   fill(roofs,color+'ee')
   if(k>.18)line(roofs,'#fffdebba',.85)
  }
  if(modifying&&active()){
   for(let j=0;j<pts.length;j++){
    const a=pts[j],b=pts[(j+1)%pts.length]
    if(!open&&near(a,b)>32)handleDot(mid(a,b),color,true)
    handleDot(a,color)
   }
  }
  if(!open&&!building){
   const [x,z,u,v]=Plan.bounds(zone.points)
   if((u-x)*k>146||modifying){
    const [a,b]=at((x+u)/2,z)
    label(zone.name+' · '+(zone.kind==='park'?'留白':number(preview.result[i].length)+' 栋'),a,b-17,12,color)
   }
  }
  ctx.restore()
 }
 function buildings(){
  if(!flags.house||compare||k<.035||(editing&&mode==='zones'))return
  for(const group of preview.result)for(const q of group){
   if(!visible(q.x,q.z,q.radius))continue
   const retail=q.kind===3,clay=['#bc825c','#a4684a','#bd916d','#996558']
   ctx.save();ctx.translate(q.x,q.z);ctx.rotate(q.yaw)
   box(1.4,1.6,q.w+1,q.d+1,'#42352366')
   box(0,0,q.w,q.d,retail?'#497579':q.kind===0?clay[Math.floor(q.x+q.z)&3]:Plan.kinds[q.kind].color)
   if(k>.17){
    box(0,-q.d*.25,q.w,q.d*.5,'#fff5cf45')
    if(retail)box(0,q.d*.45,q.w*.84,1.9,'#f5c372')
   }
   ctx.restore()
  }
 }
 function lookup(x,z){
  if(compare||k<.035)return
  const q=preview.lookup?.(x,z)
  if(q)return {name:zones[q.zone].name,type:Plan.kinds[q.kind].title,...q}
 }
 function draw(){
  if(!editing)return
  if(!ready||compare)return
  ctx.save()
  if($('showLock').checked)showLock()
  if(mode==='zones')zones.forEach(region)
  if(mode==='zones'&&selected<0)region(draft,-1)
  if(active()&&mode==='terrain'&&cursor){
   const [x,y]=cursor,[a,b]=world(x,y)
   if(inside(a,b)){
    const id=Plan.index(a,b),locked=Plan.fixed(grid,id),r=tool==='pick'?9:Math.max(3,radius()*k)
    ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2)
    ctx.fillStyle=locked?'#da493633':'#ffffff2a';ctx.fill()
    ctx.lineWidth=3;ctx.strokeStyle='#fffbed';ctx.stroke()
    ctx.lineWidth=1.6;ctx.strokeStyle=locked?'#b83522':'#114938';ctx.stroke()
    ctx.beginPath();ctx.moveTo(x-5,y);ctx.lineTo(x+5,y);ctx.moveTo(x,y-5);ctx.lineTo(x,y+5);ctx.stroke()
    label((locked?'保护区 · ':wet(id)?Plan.waterKind(grid,id)+' · 床面 ':'')+Plan.baseOf(grid,id).toFixed(1)+' m'+(Plan.level(grid,id)>0?' · 水位 '+Plan.level(grid,id).toFixed(1)+' m':''),clamp(x,65,W-65),clamp(y-r-14,16,H-14),12,locked?'#a22c21':'#0d4233')
   }
  }
  ctx.restore()
 }

 function init(){
  const local=location.protocol==='file:',link=$('editLink')
  link.textContent=editing?'看地图':'编辑地图'
  const target=local?'?edit='+(editing?'0':'1')+'&':(editing?'/':'/editor')+'?'
  const href=()=>link.href=target+'x='+Math.round(cx)+'&z='+Math.round(cz)+'&k='+k.toFixed(6)
  const [x,z,s]=['x','z','k'].map(key=>Number(editQuery.get(key)))
  const reach=editQuery.get('view')==='east'
  const south=editQuery.get('view')==='south'
  const hasView=south||reach||(inside(x,z)&&s>0&&s<=4)
  if(south){cx=2200;cz=-1100;k=Math.min(W/3400,H/3470);constrain()}
  else if(reach){cx=14200;cz=-7410;k=Math.min(W/15000,H/8300);constrain()}
  else if(hasView){cx=x;cz=z;k=s;constrain()}
  href();link.addEventListener('click',href);link.addEventListener('pointerdown',href)
  if(!editing){
   if(data.preset){zones=data.preset.zones;preview=Plan.generate(grid,zones)}
   return
  }
  ready=true;draft=newDraft();storageKey='skyarc-plan-1-'+data.base
  document.title='SkyArc · 地图编辑器';$('titleText').textContent='地图编辑器'
  document.querySelector('header small').textContent='STUDIO　/　16 M'
  for(const id of ['edBar','edHint','finishBar'])stage.append($(id))
  if(!hasView){cx=cz=0;k=minK;constrain()}
  for(const b of $('brushes').children)b.onclick=()=>chooseBrush(b.dataset.brush)
  for(const b of $('waterQuick').children)b.onclick=()=>{$('relativeWater').checked=b.dataset.alt==='-6';$('altitude').value=b.dataset.alt;chooseBrush('level')}
  $('relativeWater').onchange=()=>{$('altitude').value=$('relativeWater').checked?-6:1264;chooseBrush('level')}
  $('altitude').onchange=()=>{$('altitude').value=Math.round(clamp(+$('altitude').value,-300,4500)*8)/8;switchTool('paint')}
  $('pickHeight').onclick=()=>switchTool(tool==='pick'?'paint':'pick')
  $('amount').oninput=$('radius').oninput=()=>{meters();if(tool!=='paint')switchTool('paint')}
  $('showLock').onchange=render;$('showLayers').onclick=()=>drawer(true)
  $('foldTools').onclick=()=>$('studio').classList.toggle('folded')
  $('terrainMode').onclick=()=>tab('terrain');$('zoneMode').onclick=()=>tab('zones')
  for(const b of document.querySelectorAll('[data-site]'))b.onclick=()=>{
   const [,,x,z,extent]=places[+b.dataset.site]
   cx=x;cz=z;k=Math.min(W*.91,H*.85)/extent;constrain();closeInfo();drawer(false);cursor=null;render()
  }
  for(const t of Plan.kinds){
   const b=document.createElement('button');b.dataset.kind=t.id;b.append(dot(t),t.title)
   b.onclick=()=>kindClick(t);$('kinds').append(b)
  }
  $('zoneName').onchange=()=>updateZone({name:$('zoneName').value.trim()||current().name})
  $('density').oninput=$('angle').oninput=sliderText
  $('density').onchange=$('angle').onchange=()=>updateZone({density:+$('density').value,angle:+$('angle').value})
  $('lowFloor').onchange=$('highFloor').onchange=e=>{
   let min=clamp(Math.round(+$('lowFloor').value),1,80),max=clamp(Math.round(+$('highFloor').value),1,80)
   if(min>max){if(e.target===$('lowFloor'))max=min;else min=max}
   updateZone({min,max})
  }
  $('growthSite').onclick=()=>{
   fit([1130,-5590,3060,-4020],1.14);switchTool('paint')
   if(compact())$('studio').classList.add('folded')
  }
  $('newZone').onclick=nextZone
  $('finishZone').onclick=finish;$('popVertex').onclick=pop
  $('cancelZone').onclick=()=>{draft.points=[];summary();controls()}
  $('removeZone').onclick=()=>{if(selected>=0)editZones(()=>{zones.splice(selected,1);selected=-1;draft=newDraft()})}
  $('moveTool').onclick=pan;$('paintTool').onclick=()=>switchTool('paint')
  $('undoPlan').onclick=()=>undo(false);$('redoPlan').onclick=()=>undo(true)
  $('comparePlan').onclick=toggleCompare
  $('projectName').onchange=()=>{project=$('projectName').value.trim()||project;$('projectName').value=project;saveLater()}
  $('clearPlan').onclick=()=>ask('清空当前方案？','会清除当前的地形改动和所有规划区，已完成的修改可以撤销恢复。',()=>{
   replaceProject({edits:new Map(),zones:[],name:project});pan();say('方案已清空')
  })
  $('loadPlan').onclick=()=>$('importFile').click()
  $('importFile').onchange=e=>{load(e.target.files[0]);e.target.value=''}
  $('savePlan').onclick=exportPlan
  el.onpointerleave=()=>{cursor=null;render()}
  document.addEventListener('keydown',e=>{
   if(e.target.closest('input,select,textarea,dialog')||gesture||e.defaultPrevented)return
   if(e.metaKey||e.ctrlKey){
    if(e.key.toLowerCase()==='z'){undo(e.shiftKey);e.preventDefault()}
    else if(e.key.toLowerCase()==='s'){exportPlan();e.preventDefault()}
    return
   }
   if(e.code==='Space'&&(e.target.tagName!=='BUTTON'||!e.target.matches(':focus-visible'))){space=true;controls();e.preventDefault()}
   else if(e.key==='Escape'){drawer(false);pan();closeInfo()}
   else if(e.key==='Enter'&&draft.points.length&&!e.target.closest('button'))finish()
   else if(e.key.toLowerCase()==='b')switchTool('paint')
   else if(e.key==='Backspace'&&draft.points.length){pop();e.preventDefault()}
  })
  const release=()=>{if(space){space=false;controls()}}
  window.addEventListener('keyup',e=>{if(e.code==='Space')release()})
  window.addEventListener('blur',release)
  window.addEventListener('pagehide',()=>{if(saveTimer&&!gesture)save()})
  const preset=data.preset
  if(preset){
   project=preset.name;$('projectName').value=project
   zones=copy(preset.zones);preview=Plan.generate(grid,zones);draft=newDraft()
   saved('当前地图')
  }
  meters();form();controls()
  try{
   const cache=localStorage.getItem(storageKey)
   if(cache){replaceProject(Plan.validate(JSON.parse(cache),data.base,grid),true);if(!hasView)fitPlan()}
  }catch{saved('请导出备份',true)}
  if(south){tab('zones');pan()}
 }
 return {planted:(x,z)=>compare||!preview.lookup?.(x,z,4),buildings,lookup,init,active,pan,begin,drag,end,hover,draw,drawShore,changedTile,flush}
})()

const $=id=>document.getElementById(id),fmt=n=>n.toLocaleString('zh-CN')
const dialog=$('detail'),canvas=$('model'),still=$('still')
const num=(x,n)=>Math.max(0,Math.min(n-1,Math.floor(Number(x)||0)))
let all=[],shown=[],cat='全部',active,index=0,points,view,read,mode='model',request=0
const thumb=a=>a.kind==='sheet'?a.id+'-atlas.png':a.id+'.webp'
const types={model:'三维模型',native:'游戏模型',side:'正视',top:'俯视','side-far':'远景正视','top-far':'远景俯视',atlas:'完整图集'}
const texture=a=>a.tree!=null||a.kind==='sheet'
function pick(a){return cat==='全部'||a.cat===cat||cat==='原始贴图'&&texture(a)}
function tile(a){
 const tex=cat==='原始贴图'&&a.tree!=null
 const el=document.createElement('button')
 el.className='card'
 el.innerHTML='<div class="studio shot'+(a.kind==='sheet'?' dark':'')+'"><span class="num">#'+a.id+'</span><span class="tag">'+(tex||a.kind==='sheet'?'PNG':a.landmark?'地标 HD':a.hd?'HD':texture(a)?'3D + PNG':'3D')+'</span><img loading="lazy" decoding="async" alt="" src="'+(tex?a.id+'-side.png':thumb(a))+'"></div><div class="caption"><b>'+a.name+'</b><div class="row"><span>'+a.sub+'</span><span>'+(tex?'4 张贴图':a.n?fmt(a.n)+(a.origin==='仅城市源模型'?' 设计点':' 处'):a.res||'模型')+'</span></div></div>'
 el.onclick=()=>openItem(a,0,tex?'side':a.dual&&a.hd?'native':'model')
 return el
}
function filters(sub=''){
 $('nav').replaceChildren()
 for(const c of ['全部',...new Set(all.map(a=>a.cat))]){
  const b=document.createElement('button')
  const n=all.filter(a=>c==='全部'||a.cat===c||c==='原始贴图'&&texture(a)).length
  b.innerHTML=c+'<small>'+n+'</small>';b.classList.toggle('chosen',c===cat)
  b.setAttribute('aria-pressed',c===cat)
  b.onclick=()=>{cat=c;$('q').value='';filters();draw(true)}
  $('nav').append(b)
 }
 const chosen=$('nav').querySelector('.chosen')
 $('nav').scrollLeft=chosen.offsetLeft-$('nav').clientWidth*.4
 $('choose').value=cat
 $('sub').replaceChildren(new Option('所有细分类型',''))
 for(const s of new Set(all.filter(pick).map(a=>a.sub)))$('sub').add(new Option(s,s))
 $('sub').value=sub
}
function draw(scroll=false){
 const words=$('q').value.toLowerCase().trim().replace(/^#/,'').split(/\s+/)
 shown=all.filter(a=>pick(a)&&(!$('sub').value||a.sub===$('sub').value)&&words.every(w=>[a.name,a.en,a.key,a.id,a.cat,a.sub,a.origin,a.hd?'玻璃 HD':'',a.landmark?'重点地标':'',texture(a)?'贴图 纹理':'',['航空器','陆路交通','船艇'].includes(a.cat)?'交通工具':'',a.cat==='树木植被'?'树木 植物 森林':'',a.cat==='航空器'?'飞机':'',a.cat==='船艇'?'船舶':''].join(' ').toLowerCase().includes(w)))
 $('summary').textContent=fmt(shown.length)+' 个条目'
 const url=new URL(location.href)
 if(cat==='全部')url.searchParams.delete('cat')
 else url.searchParams.set('cat',cat)
 history.replaceState(history.state,'',url.pathname+url.search+url.hash)
 $('empty').hidden=!!shown.length;$('list').replaceChildren()
 const groups=new Map()
 for(const a of shown){
  const group=cat==='全部'?a.cat:a.sub
  if(!groups.has(group))groups.set(group,[])
  groups.get(group).push(a)
 }
 shown=[...groups.values()].flat()
 for(const [name,list] of groups){
  const section=document.createElement('section');section.className='group'
  section.innerHTML='<h2>'+name+' <small>'+list.length+'</small></h2><div class="grid"></div>'
  const grid=section.querySelector('.grid')
  for(const a of list)grid.append(tile(a))
  $('list').append(section)
 }
 if(scroll)window.scrollTo(0,Math.max(0,document.querySelector('.intro').getBoundingClientRect().bottom+scrollY))
}
$('choose').onchange=e=>{cat=e.target.value;$('q').value='';filters();draw(true)}
$('q').oninput=()=>draw()
$('sub').onchange=()=>draw(true)
$('reset').onclick=()=>{$('q').value='';cat='全部';filters();draw()}
function hash(){return '#'+active.id+'-'+(index+1)+'-'+mode}
function locationUI(){
 const a=active,n=a.n
 history.replaceState(history.state,'',location.pathname+location.search+hash())
 $('loc').hidden=$('jump').hidden=!n
 $('distribution').hidden=n<2
 if(!n)return
 $('count').textContent=(a.origin==='仅城市源模型'?'设计位置':'场景位置')+' · '+fmt(n)+' 处'
 $('pager').hidden=n===1
 $('idx').max=n;$('idx').value=index+1
 $('back').disabled=index===0;$('forward').disabled=index===n-1
 const [x,z]=points?[points[2*index],points[2*index+1]]:index===0?a.first:[]
 $('location').textContent=x==null?'读取位置中…':'X '+x+' m   /   Z '+z+' m'
 const link='/?asset='+a.id+'&site='+(index+1)+'&tab='+mode
 $('jump').href=link
 $('distribution').href=link+'&all=1'
}
function setIndex(i){
 index=num(i,active.n)
 locationUI()
 if(['model','native'].includes(mode)&&active.models>1)display()
}
$('idx').onchange=e=>setIndex(Number(e.target.value)-1)
$('idx').onkeydown=e=>{if(e.key==='Enter')e.target.blur()}
$('back').onclick=()=>setIndex(index-1)
$('forward').onclick=()=>setIndex(index+1)
$('random').onclick=()=>setIndex((index+1+Math.floor(Math.random()*(active.n-1)))%active.n)
function fit(){
 if(!view||!active||canvas.hidden)return
 const r=Math.min(devicePixelRatio,2)
 view.resize(Math.max(1,Math.round(canvas.clientWidth*r)),Math.max(1,Math.round(canvas.clientHeight*r)))
}
new ResizeObserver(fit).observe($('screen'))
$('home').onclick=()=>view.reset()
$('top').onclick=()=>view.plan()
$('more').onclick=()=>view.scale(1.25)
$('less').onclick=()=>view.scale(.8)
let glassOn=false
function highlight(on){
 glassOn=on
 view?.glass(on)
 $('glass').setAttribute('aria-pressed',String(on))
 $('glass').textContent=on?'恢复材质':'标出玻璃'
 $('notice').textContent=on?'青色标出玻璃面 · 拖动旋转':'拖动旋转 · 双指或滚轮缩放'
}
$('glass').onclick=()=>highlight(!glassOn)
function display(){
 $('facade').hidden=true
 const a=active,tex=!['model','native'].includes(mode)
 locationUI()
 for(const b of $('tabs').children)b.classList.toggle('chosen',b.dataset.key===mode)
 $('screen').classList.toggle('texture',tex)
 $('download').hidden=!tex
 $('palette').replaceChildren();$('palette').hidden=true
 $('stats').textContent=''
 canvas.hidden=$('tools').hidden=true
 still.hidden=false
 still.src=tex?a.id+'-'+mode+'.png':thumb(a)
 still.alt=a.name+' · '+types[mode]
 if(tex){
  $('download').href=still.src;$('download').download=still.src.split('/').pop()
  $('stats').textContent=(a.res||(mode.endsWith('far')?'12 × 14':'128 × 112'))+' px　·　PNG　·　'+(a.key==='flight-sheet'?'透明度通道':'RGBA')
  $('notice').textContent=types[mode]+' · 原贴图'
  return
 }
 $('notice').textContent='载入三维模型…'
 if(a.dual)$('subtitle').textContent=mode==='native'?(a.hd?'原生游戏 · Blender 高精度立面':'原生游戏 · district.bin'):'城市源模型 · 设计细节'
 if(!read)return
 try{
  const model=read(index%a.models,mode==='native')
  if(a.styles){
   $('name').textContent=mode==='native'?a.styles[index]:a.name
   if(mode==='native')$('subtitle').textContent='原分组 · '+a.name+'　/　原生游戏立面'
  }
  canvas.hidden=false;fit()
  const {dimensions,triangles,colors}=view.show(a,model)
  still.hidden=true;$('tools').hidden=false
  $('stats').textContent=(model.label?model.label+'　':'')+fmt(triangles)+' 个三角面　·　'+(a.tree!=null?'场景高度约 '+a.height+' 米':'包围盒 '+dimensions.map(x=>Number(x.toFixed(x<2?2:1))).join(' × ')+' 米')
  $('palette').hidden=false
  for(const c of colors){
   const sw=document.createElement('span');sw.style.background=c;sw.title=c;sw.ariaLabel=c
   $('palette').append(sw)
  }
  if(model.before){
   $('facade').hidden=false
   const name=a.landmark?'重点地标':'高精度立面'
   $('budget').innerHTML='<strong>'+name+'　'+(triangles/model.before).toFixed(2)+'×</strong>'+fmt(model.before)+' → '+fmt(triangles)+' 面<br>'+fmt(model.panes)+' 块新增玻璃'
  }
  highlight(!!model.before&&glassOn)
 }catch(e){fallback(e)}
}
function fallback(e){
 console.error(e);canvas.hidden=$('tools').hidden=true;still.hidden=false
 $('notice').textContent='三维视图暂不可用，显示样本预览'
}
function notes(a){
 if(a.tree!=null)return '模型取自 Grove.blend，按标准树形展示。贴图来自游戏原图集，按显示方向排列。位置精确到米，高度随地形变化。'
 if(a.kind==='sheet')return a.key==='flight-sheet'?'游戏 HUD 的原始字形透明度通道，以白色显示。':'游戏使用的完整植被纹理。上方为正视与俯视，下缘为远景小图。可按树种查看单张。'
 const base='色条取自模型顶点。'
 if(a.origin==='仅城市源模型')return '此项保留在城市设计源文件中，当前原生版未加载。地图标记为设计位置。'
 if(a.hd)return '游戏模型采用 Blender 批量制作的独立玻璃面与窗框。可用「标出玻璃」查看玻璃位置，旋转模型查看环境反光。面数按本处的原生近景模型统计。'
 if(a.dual)return base+'源模型展示设计细节，游戏模型展示原生版采用的几何和配色。窗格、路面等程序材质使用简化预览，移动车辆展示初始位置。'
 if(a.key==='fleet-rescue')return base+'两处停机坪及一个巡航中心，第三处表示巡航中心。'
 if(a.cat==='机场')return base+'建筑与站坪按场景分组，位置为各组中心。'
 if(!a.n)return base+'该模型随玩家移动，无固定地图位置。'
 return base+'坐标取自游戏场景，按米显示。'
}
async function openItem(a,i=0,tab='model',linked=false){
 const token=++request
 active=a;index=num(i,a.n||1);read=null;points=null;view?.clear()
 const tabs=a.dual?['model','native']:a.kind==='sheet'?['atlas']:a.tree!=null?['model','side','top','side-far','top-far']:['model']
 glassOn=false
 mode=tabs.includes(tab)?tab:a.hd&&a.dual?'native':tabs[0]
 $('number').textContent='#'+a.id
 $('category').textContent=a.cat+' / '+a.sub
 $('name').textContent=a.name;$('subtitle').textContent=a.origin+(a.en?'　·　'+a.en:'')
 $('explain').textContent=notes(a)
 $('tabs').replaceChildren()
 for(const k of tabs){
  if(tabs.length===1)break
  const b=document.createElement('button');b.textContent=a.dual&&k==='model'?'源模型':types[k];b.dataset.key=k
  b.onclick=()=>{mode=k;display();if((mode==='model'||mode==='native')&&!read)loadModel()}
  $('tabs').append(b)
 }
 if(!dialog.open){
  if(!linked)history.pushState({fromList:true},'',location.pathname+location.search+hash())
  dialog.showModal()
 }
 dialog.scrollTop=0;display()
 if(a.n>1)fetch(a.id+'.pts.gz').then(r=>{if(!r.ok)throw Error('未取得位置');return r.arrayBuffer()}).then(b=>{
  if(request!==token)return
  if(b.byteLength!==4*a.n)throw Error('位置数据不完整')
  points=new Int16Array(b);locationUI()
 }).catch(()=>{if(request===token)$('location').textContent='位置暂时无法载入'})
 let loading=false
 async function loadModel(){
  if(loading)return
  loading=true
  try{
   const lib=await import('./viewer.js')
   if(token!==request)return
   view??=lib.viewer(canvas)
   const get=await lib.source(a)
   if(token!==request)return
   read=get
   if(mode==='model'||mode==='native')display()
  }catch(e){if(token===request&&['model','native'].includes(mode))fallback(e)}
  finally{loading=false}
 }
 if(mode==='model'||mode==='native')loadModel()
}
function step(dir){
 const choices=shown.includes(active)?shown:all
 openItem(choices[(choices.indexOf(active)+dir+choices.length)%choices.length],0,cat==='原始贴图'?'side':'')
}
$('prev').onclick=()=>step(-1)
$('next').onclick=()=>step(1)
function hide(){
 request++;active=null;read=null;points=null;view?.clear();dialog.close()
}
function close(){
 if(history.state?.fromList)history.back()
 else{history.replaceState(null,'',location.pathname+location.search);hide()}
}
$('close').onclick=close
dialog.oncancel=e=>{e.preventDefault();close()}
dialog.onclick=e=>{if(e.target===dialog)close()}
function restore(){
 const [id,i,...tail]=location.hash.slice(1).split('-')
 const a=all.find(a=>a.id===Number(id))
 if(a)openItem(a,Number(i)-1,tail.join('-'),true)
 else if(dialog.open)hide()
}
window.onpopstate=restore
try{
 const r=await fetch('index.json')
 if(!r.ok)throw Error('目录加载失败')
 all=await r.json();for(const c of ['全部',...new Set(all.map(a=>a.cat))])$('choose').add(new Option(c,c));const c=new URLSearchParams(location.search).get('cat');if(all.some(a=>a.cat===c))cat=c;filters();draw();restore()
}catch(e){$('summary').textContent='图鉴暂时无法加载，请刷新。';console.error(e)}


"use strict"
const $=s=>document.getElementById(s), el=$('map'),ctx=el.getContext('2d'),stage=$('stage'),I=$('inspect')
const N=3073,edge=24576,span=edge*2,clamp=(v,a,b)=>Math.max(a,Math.min(v,b))
const scale=(v,a,b)=>clamp((v-a)/(b-a),0,1)
let W,H,ratio,minK,k=0,cx=0,cz=0,data,grid,base,plain,places,labels=[],guide=-1,sel=null
let A=null,B=null,measuring=false,queued=false,initial=true,lastStep=0
const mono='ui-monospace, Menlo, monospace',font='-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif'
const flags={},layerInfo=[
 ['contour','等高线','#926042'],['coast','近岸水线','#177883'],['forest','林地','#528862'],['roads','道路','#db8d36'],['house','建筑','#664b3c'],
 ['air','机场','#354b59'],['boat','泊船','#288da4'],['labels','地名','#243b39'],['grid','坐标网','#8f9e9e']]
for(const [id,name,color] of layerInfo){
 const l=document.createElement('label');flags[id]=id!=='grid'
 l.innerHTML='<i style="background:'+color+'"></i>'+name+'<input type="checkbox" id="l-'+id+'" '+(flags[id]?'checked':'')+'>'
 l.querySelector('input').onchange=e=>{flags[id]=e.target.checked;render()}
 $('layers').append(l)
}
const wet=i=>grid[i*4+2]&3, elev=i=>wet(i)?Plan.level(grid,i):Plan.baseOf(grid,i), trees=i=>grid[i*4+3]
function sample(x,z){
 const u=clamp((x+edge)/16,0,N-1),v=clamp((z+edge)/16,0,N-1),i=Math.min(N-2,Math.floor(u)),j=Math.min(N-2,Math.floor(v)),a=u-i,b=v-j,m=j*N+i
 const t=Math.round(u)+N*Math.round(v)
 const h=a+b<1?elev(m)*(1-a-b)+elev(m+1)*a+elev(m+N)*b:elev(m+1)*(1-b)+elev(m+N)*(1-a)+elev(m+N+1)*(a+b-1)
 return {h:wet(t)?elev(t):h,water:wet(t),trees:trees(t)}
}
const raster=(n=N)=>{const c=document.createElement('canvas');c.width=c.height=n;return c}
let lut
function terrain(){
 const table=[[0,232,224,183],[24,221,226,186],[185,184,207,157],[620,151,180,129],[970,137,160,116],[1440,188,178,133],[1970,192,163,130],[2370,176,162,148],[2770,209,207,194],[3090,251,252,249],[5000,255,255,255]]
 lut=Array.from({length:4501},(_,i)=>{
   const n=table.findIndex(r=>r[0]>i),a=table[n-1],b=table[n]
   return a.slice(1).map((v,c)=>v+(b[c+1]-v)*scale(i,a[0],b[0]))
 })
 plain=raster();base=raster()
 repaint(0,0,N-1,N-1)
}
function repaint(x0,y0,x1,y1){
 const l=Math.max(0,x0-1),r=Math.min(N-1,x1+1),t=Math.max(0,y0-1),b=Math.min(N-1,y1+1)
 const w=r+1-l,hg=b+1-t,q=plain.getContext('2d'),pixels=q.createImageData(w,hg),rgb=pixels.data
 for(let j=t;j<=b;j++)for(let i=l;i<=r;i++){
   const u=i+j*N,o=4*((j-t)*w+i-l),h=elev(u)
   if(wet(u)){
     // Keep the estuary colour continuous across the last positive river stage.
     const type=Plan.waterKind(grid,u)
     const east=type==='河流'
     const arm=east?scale(i,2150,2260):0
     const fresh=type==='湖泊'?1:east?1-scale(i,2690,2811):0
     const d=Math.sqrt(clamp((h-Plan.baseOf(grid,u))/(115-fresh*(61+24*arm)),0,1))
     rgb[o]=163-d*(102+13*fresh);rgb[o+1]=218-d*(86-28*fresh);rgb[o+2]=213-d*(49-10*fresh)
     if(east){rgb[o]-=21*fresh;rgb[o+1]-=12*fresh;rgb[o+2]-=43*fresh}
   }else{
     const dx=(elev(i===N-1?u:u+1)-elev(i?u-1:u))/32,dz=(elev(j===N-1?u:u+N)-elev(j?u-N:u))/32
     const light=clamp((.79+.76*dx+.89*dz)/Math.sqrt(1+1.9*(dx*dx+dz*dz))-.79,-.72,.36)
     const color=lut[clamp(Math.floor(h),0,4500)]
     for(let a=0;a<3;a++)rgb[o+a]=color[a]*(1+light*.66)-light*a*12

   }
   rgb[o+3]=255
 }
 q.putImageData(pixels,l,t)
 for(let j=t;j<=b;j++)for(let x=l;x<=r;x++){
  const i=j*N+x
  const n=trees(i)
  if(n&&!wet(i)){
   const f=(43+Math.min(1,n/4)*124)/255,o=4*((j-t)*w+x-l)
   rgb[o]+=(20-rgb[o])*f;rgb[o+1]+=(87-rgb[o+1])*f;rgb[o+2]+=(61-rgb[o+2])*f
  }
 }
 base.getContext('2d').putImageData(pixels,l,t)
 contours.clear()
}
function sites(){
 const [x,z,h]=data.peak
 places=[
 ['滨海城区','滨河天际线',2340,-2710,4750,'两岸道路绕开河口和丘陵。向东是山麓住宅区，向南沿岸可到主机场。放大可点选街道与楼群。','Y'],
 ['主机场','3,240 m',1160,6200,4100,'跑道两侧为平行滑行道，东侧是航站楼和通往城市的接驳路。','F8'],
 ['南部海湾','自然岸线',3360,20544,2040,'沿海林地向南伸入海湾，东南侧散布浅滩和礁石。','U'],
 ['西部大陆','西侧延伸',-21100,0,8400,'大陆向西延伸至地图之外，北岸与南岸仍然临海。',''],
 ['高山湖','湖面 738 m',-6800,4340,6480,'湖西南岸分布着七栋木屋和旅店。沿湖岸向南，可看到双线索道爬升至山顶。','F9'],
 ['半岛索道','1.38 km',-8215,5710,2080,'从湖边出发，经八座塔到达山顶站。虚线是索道中心线，沿线数字为索缆标高。','F9'],
 ['东部山湖','湖面 1,264 m',8920,-7930,6200,'东南岸伸入山谷，湖水向东经峡谷、回水湾和潮汐河口汇入大海。',''],
 ['西岭最高点',Math.round(h).toLocaleString('en-US')+' m',x,z,5600,'全图 16 米格网中海拔最高的采样点为 '+h.toFixed(1)+' 米。可用测距查看山脊剖面。',''],
 ['东湖峡谷','上游急弯',11264,-7400,2800,'湖口下游河床转陡，两侧收成狭谷。可以沿水面测量落差。',''],
 ['中游河谷','峡谷与河湾',14848,-7220,4600,'河道绕过岩脊，在峡谷下方逐渐展宽。',''],
 ['东部河口','潮汐河段',19200,-7360,4800,'下游水面降至海平面，河湾与东侧外海相接。',''],
 ['南部半岛','住宅与商街',2200,-1100,3400,'从滨河运动场到南端海岬。暖色屋顶为低层住宅，青色为沿街商铺，点选新建筑可查看楼层。','']]
 const anchors={gateway:'门户双塔',beacon:'灯塔楼',sail:'帆形塔',observation:'观景塔',spiral:'螺旋塔',wheel:'摩天轮',stadium:'体育场',park:'滨河公园',industry:'工业区'}
 const venue=['大学回廊','植物温室','旧交易所','滨河运动场','潟湖酒店','网球场','新月别墅','海水浴场']
 labels=places.map(([title,,x,z],n)=>[title,x,z,n])
 for(const [id,p] of Object.entries(data.anchors))labels.push([anchors[id]||id,...p,-1])
 for(const [i,title] of venue.entries())labels.push([title,...data.places[i].slice(1),-1])
 labels.push(['湖畔旅店',-7936,5020,-1],['山顶站',-8465,6376,-1],['航站楼',1320,6424,-1],['展机坪',957,6150,-1])
 for(const [i,[title,brief]] of places.entries()){
    const a=document.createElement('button');a.className='entry'
    a.innerHTML='<i>'+String(i+1).padStart(2,'0')+'</i><b>'+title+'</b><span>'+brief+'</span>'
    a.onclick=()=>go(i);$('places').append(a)
 }
}
const at=(x,z)=>[(x-cx)*k+W/2,(z-cz)*k+H/2], world=(x,y)=>[(x-W/2)/k+cx,(y-H/2)/k+cz]
const inside=(x,z)=>Math.abs(x)<=edge&&Math.abs(z)<=edge
function constrain(){k=clamp(k,minK,4);cx=clamp(cx,-edge,edge);cz=clamp(cz,-edge,edge)}
function size(){
 const rel=k/minK||1
 W=stage.clientWidth;H=stage.clientHeight;ratio=Math.min(2,devicePixelRatio||1)
 el.width=Math.round(W*ratio);el.height=Math.round(H*ratio);el.style.width=W+'px';el.style.height=H+'px'
 minK=(Math.min(W,H)-Math.min(74,Math.min(W,H)*.11))/span
 k=rel*minK;constrain();render()
}
function render(){if(!queued){queued=true;requestAnimationFrame(()=>{queued=false;paint()})}}
function zoom(f,x=W/2,y=H/2){
 const [a,b]=world(x,y);k=clamp(k*f,minK,4);cx=a-(x-W/2)/k;cz=b-(y-H/2)/k
 constrain();render()
}
function buttonStates(){
 Array.from($('places').children).forEach((b,i)=>b.classList.toggle('chosen',guide===i))
 $('measure').setAttribute('aria-pressed',String(measuring))
 el.classList.toggle('measure',measuring)
}
function closeInfo(){sel=null;I.hidden=true;guide=-1;A=B=null;measuring=false;$('note').hidden=true;buttonStates();render()}
function card(title,sub,content){
 I.innerHTML='<button class="x" aria-label="关闭">×</button><h3></h3><p></p>'+content
 I.querySelector('h3').textContent=title;I.querySelector('p').textContent=sub
 I.querySelector('button').onclick=closeInfo;I.hidden=false
}
function go(i){
 closeInfo();drawer(false);guide=i
 const [title,,x,z,extent,desc,key]=places[i]
 k=Math.min(W*.84,H*.78)/extent
 cx=x;cz=z
 if(W>760)cx-=Math.min(132,W*.1)/k
 if(W<=760)cz-=H*.095/k
 constrain();buttonStates()
 card(title,desc,'<div class="row"><b>'+coords(x,z)+'</b>'+(key?'<span>Mac · '+key+'</span>':'')+'</div>')
 render()
}
function coords(x,z){return 'X '+Math.round(x)+'　Z '+Math.round(z)}
function read(x,z){
 if(!inside(x,z)){$('xy').textContent='X / Z　·　米';return}
 const {h,water}=sample(x,z)
 $('xy').textContent=coords(x,z)+'　'+(water?Plan.waterKind(grid,Plan.index(x,z)):'海拔')+' '+Math.round(h)+' m'
}
function drawer(show){$('drawer').classList.toggle('open',show);$('menu').setAttribute('aria-expanded',String(show))}
const visible=(x,z,w=0)=>Math.abs(x-cx)<W*.5/k+w&&Math.abs(z-cz)<H*.5/k+w
function path(points,seal=false){
 const p=new Path2D()
 for(let i=0;i<points.length;i+=2)p.lineTo(points[i],points[i+1])
 if(seal)p.closePath()
 return p
}
function line(p,col,width){ctx.strokeStyle=col;ctx.lineWidth=width;ctx.stroke(p)}
function fill(p,col){ctx.fillStyle=col;ctx.fill(p)}
function box(x,z,w,d,color){ctx.fillStyle=color;ctx.fillRect(x-w*.5,z-d*.5,w,d)}
function stamp(x,z,a,w,d,color){ctx.save();ctx.translate(x,z);ctx.rotate(a);box(0,0,w,d,color);ctx.restore()}
function label(text,x,y,px,color,halo='#fffdf2dc',align='center'){
 ctx.font='600 '+px+'px '+font;ctx.textBaseline='middle';ctx.textAlign=align
 ctx.lineWidth=3.2;ctx.lineJoin='round';ctx.strokeStyle=halo;ctx.strokeText(text,x,y)
 ctx.fillStyle=color;ctx.fillText(text,x,y)
}
// Keep the packed edges as typed views. Build vector paths only for visible
// coastal tiles and release old paths as the user pans along the archipelago.
const shoreTiles=[],coastPaths=new Map()
function indexShore(buf){
 const words=new DataView(buf.buffer,buf.byteOffset,buf.byteLength)
 for(let i=0;i<buf.byteLength;){
   const id=words.getUint32(i,true),n=words.getUint32(i+4,true)
   const x=id%48*1024-edge,z=Math.floor(id/48)*1024-edge
   const edges=new Uint16Array(buf.buffer,buf.byteOffset+i+8,n*4)
   shoreTiles.push({id,x,z,edges});i+=8+n*8
 }
}
function drawShore(){
 if(!flags.coast||k<.065)return
 for(const {id,x,z,edges} of shoreTiles){
   if(!visible(x+512,z+512,512))continue
   if(editing&&Editor.changedTile(id))continue
   let p=coastPaths.get(id)
   if(!p){
     p=new Path2D()
     for(let j=0;j<edges.length;j+=4){
       p.moveTo(x+edges[j]/32,z+edges[j+1]/32)
       p.lineTo(x+edges[j+2]/32,z+edges[j+3]/32)
     }
     if(coastPaths.size>=144)coastPaths.delete(coastPaths.keys().next().value)
     coastPaths.set(id,p)
   }
   ctx.lineCap='round'
   line(p,'#fcf1c5d0',2.6/k)
   line(p,'#106c77de',1.15/k)
 }
 if(editing)Editor.drawShore()
}
// Each triangle follows the SW–NE diagonal in sky_world::ground. Project an
// isoline at every crossing of a lattice level, skipping constant water faces.
const contours=new Map()
function isolines(tx,tz,delta,step){
 const id=[tx,tz,delta,step].join('/');if(contours.has(id))return contours.get(id)
 const paths=[new Path2D(),new Path2D()],notes=[]
 const x0=tx*192,z0=tz*192
 function tri(x,y,s,a,b,c){
   const lo=Math.min(a,b,c),hi=Math.max(a,b,c)
   if(lo===hi)return
   for(let h=(Math.floor(lo/delta)+1)*delta;h<=hi;h+=delta){
     const ab=(a<h)!==(b<h),ac=(a<h)!==(c<h)
     const u=ab?(h-a)/(b-a):0,v=ac?(h-a)/(c-a):0
     const t=ab&&ac?0:(h-b)/(c-b)
     const x1=x+s*(ab?u:0),y1=y+s*(ab?0:v)
     const x2=x+s*(ab&&ac?0:1-t),y2=y+s*(ab&&ac?v:t)
     const major=h%(delta*5)===0,p=paths[+major]
     p.moveTo(x1,y1);p.lineTo(x2,y2)
     if((major||k>.16)&&notes.length<26&&(notes.length===0||Math.hypot(x1-notes.at(-1)[0],y1-notes.at(-1)[1])>340))notes.push([x1,y1,h])
   }
 }
 for(let j=z0;j<z0+192;j+=step)for(let i=x0;i<x0+192;i+=step){
   const m=j*N+i,x=i*16-edge,z=j*16-edge,s=step*16
   const a=elev(m),b=elev(m+step),c=elev(m+N*step),d=elev(m+(N+1)*step)
   tri(x,z,s,a,b,c);tri(x+s,z+s,-s,d,c,b)
 }
 if(contours.size>=360)contours.delete(contours.keys().next().value)
 const batch={paths,notes};contours.set(id,batch);return batch
}
function drawContours(){
 const gap=+$('step').value||(k<.022?500:k<.064?200:k<.15?100:k<.49?50:20)
 lastStep=gap
 $('fine').textContent=flags.contour?'等高距 '+gap+' m　·　粗线每 '+(gap*5)+' m':'等高线已隐藏'
 if(!flags.contour)return []
 const note=[],step=k<.024?8:k<.05?4:k<.092?2:1
 ctx.lineCap='round'
 for(let z=0;z<16;z++)for(let x=0;x<16;x++)if(visible(x*3072+1536-edge,z*3072+1536-edge,1536)){
    const {paths,notes}=isolines(x,z,gap,step)
    line(paths[0],'#5d452349',.62/k);line(paths[1],'#6b412584',1.17/k)
    note.push(...notes)
 }
 return note
}

let annotations=[],riverBoundary=[]
function vectors(){
 const px=1/k
 ctx.lineJoin='round';ctx.lineCap='round'
 const river=data.river
 const water=path([...river.flatMap(r=>r.slice(0,2)),...river.slice().reverse().flatMap(r=>r.slice(2))],true)
 line(water,'#689e9f',1.8*px);fill(water,'#58a899')
 if(flags.forest&&k>.135){
    ctx.fillStyle='#43806499';ctx.beginPath()
    const r=clamp(1.9*k,.6,3)*px
    for(const [x,z] of data.trees)if(visible(x,z,5)&&Editor.planted(x,z)){ctx.moveTo(x+r,z);ctx.arc(x,z,r,0,Math.PI*2)}
    ctx.fill()
 }
 if(k>.035){
    for(const [kind,x,z,x1,z1,x2,z2] of data.face){
      if(!visible(x,z,350))continue
      const air=z<9000||x>=3800
      if(!(air?flags.air:flags.house))continue
      const poly=path([x,z,x1,z1,x2,z2],true),color=kind?'#886b52':air?'#b5b8af':'#c4b295'
      fill(poly,color);line(poly,color,.5*px)
    }
 }
 if(flags.roads){
    for(const outline of [true,false])for(let rank=0;rank<3;rank++)for(const road of data.roads){
      const [,tier,w,p]=road
      if(rank!==tier||k<.028&&rank===0||!visible(p[0],p[1],road.radius))continue
      const width=Math.max([.55,.94,1.46][rank]*px,w)
      line(road.shape,outline?'#745f45ab':['#fffae8','#ffe5a0','#f7a340'][rank],width+(outline?(k>.035?1.65:.7)*px:0))
    }
 }
 if(flags.house){
    for(const [x,z,w,d,r,h] of data.blocks){
       if(!visible(x,z,w+d)||h<1||k<.022&&h<15)continue
       const color=h>=65?'#443e36':h>22?'#695547':z>19500?'#af6448':'#987e67'
       if(k<.062){box(x,z,Math.max(w,px*.9),Math.max(d,px*.9),color);continue}
       stamp(x+Math.min(8,h*.16),z+Math.min(8,h*.16),r,w,d,'#5838213a')
       stamp(x,z,r,w,d,color)
       if(k>.23&&Math.min(w,d)>6)stamp(x,z,r,w-2,d-2,h>40?'#9d8d79':z>19500?'#de906a':'#c5a184')
    }
    const cable=path(data.cable.flatMap(([x,z])=>[x,z]))
    line(cable,'#fff8e4',2.8*px);ctx.setLineDash([4*px,3*px]);line(cable,'#734935',1.6*px);ctx.setLineDash([])
    for(const [i,[x,z,h]] of data.cable.entries()){
       if(i===0||i===9)stamp(x,z,.37,Math.max(22,4*px),Math.max(32,4*px),'#633d2e')
       else if(k>.04)box(x,z,6*px,6*px,'#613e31')
       if(k>.22&&i>0&&i<9)annotations.push([h+' m',x+32*px,z])
    }
 }
 if(flags.air)for(const [x,z,w,d,t,r,a,b,j,l] of data.field){
    const gray='#626e70'
    if(k>.034)for(const dir of [-1,1]){
       box(x+t*dir,z,2*r,2*b,gray)
       for(const v of [l,j,-j,-l])box(x+a*.5*dir,z+v,a,r*2,gray)
       box(x+t*dir,z,1.25*px,2*b,'#f4c85a')
    }
    const width=Math.max(2*w,3.3*px)
    box(x,z,width+1.7*px,2*d+1.7*px,'#f6f4df')
    box(x,z,width,2*d,'#2d4651')
    if(k>.052){
       ctx.setLineDash([12*px,8*px]);line(path([x,z-d+26,x,z+d-26]),'#fff',1.2*px);ctx.setLineDash([])
       for(const dir of [-1,1])box(x,z+dir*(d-23),w*1.65,6,'#fffcea')
    }
 }
 if(flags.boat&&k>.022)for(const [x,z,yaw,s] of data.boat)if(visible(x,z,100)){
    const d=Math.max(12*s,4.4*px)
    ctx.save();ctx.translate(x,z);ctx.rotate(-yaw)
    const ship=path([0,-d,-.34*d,-.36*d,-.34*d,.74*d,.34*d,.74*d,.34*d,-.36*d],true)
    line(ship,'#effcf9',1.2*px);fill(ship,'#0b6279');ctx.restore()
 }
 if(flags.grid){
    const d=k<.038?5000:k<.14?1000:k<.6?500:100
    for(let v=-Math.floor(edge/d)*d;v<=edge;v+=d){
       line(path([v,-edge,v,edge]),'#173c4750',.85*px);line(path([-edge,v,edge,v]),'#173c4750',.85*px)
       if(visible(v,cz))annotations.push([(v/1000)+' E',v,Math.max(-edge+15*px,cz-(H*.5-18)*px)])
       if(visible(cx,v))annotations.push([(-v/1000)+' N',Math.max(-edge+20*px,cx-(W*.5-32)*px),v])
    }
 }
}
let hits=[]
function lettering(notes){
 const busy=[],narrow=W<610
 hits=[]
 const reserve=(x,y,w,h)=>{
   if(x-w/2<3||x+w/2>W-3||y-h/2<4||y+h/2>H-5)return false
   for(const [a,b,c,d] of busy)if(Math.abs(a-x)<(w+c)*.5+3&&Math.abs(b-y)<(h+d)*.5+3)return false
   busy.push([x,y,w,h]);return true
 }
 if(!I.hidden)busy.push([I.offsetLeft+I.offsetWidth/2,I.offsetTop+I.offsetHeight/2,I.offsetWidth,I.offsetHeight])
 busy.push([W-40,95,62,190])
 busy.push([175,H-33,340,47])
 if(flags.labels){
  const list=labels.slice().sort((a,b)=>(b[3]===guide&&guide>=0)-(a[3]===guide&&guide>=0))
  for(const [name,x,z,id] of list){
    if(id<0&&k<.08||id===5&&k<.026||id===3&&k<.052||!visible(x,z))continue
    const [u,v]=at(x,z),main=id>=0,fs=main?(narrow?12:14):12
    const width=name.length*fs+(main?21:11),height=main?27:21
    let loc
    for(const [a,b] of [[width/2+10,0],[-width/2-10,0],[0,-21],[0,23],[width/2+8,-21],[-width/2-8,22]]){
       if(reserve(u+a,v+b,width,height)){loc=[u+a,v+b];break}
    }
    if(!loc)continue
    const [mx,my]=loc
    ctx.beginPath();ctx.moveTo(u,v);ctx.lineTo(mx,my);ctx.strokeStyle='#23483fbf';ctx.lineWidth=1;ctx.stroke()
    ctx.beginPath();ctx.arc(u,v,main?4:2.6,0,2*Math.PI);ctx.fillStyle=main?'#a95728':'#315951';ctx.fill()
    ctx.strokeStyle='#fff';ctx.lineWidth=1.7;ctx.stroke()
    ctx.beginPath();ctx.roundRect(mx-width/2,my-height/2,width,height,main?5:3)
    const selected=guide>=0&&id===guide
    ctx.fillStyle=selected?'#12574c':main?'#fffcf1f5':'#fffef3db';ctx.fill()
    ctx.font='600 '+fs+'px '+font;ctx.fillStyle=selected?'#fff':'#234039';ctx.textAlign='center';ctx.textBaseline='middle'
    ctx.fillText(name,mx,my+1)
    hits.push({name,x,z,id,mx,my,width,height})
  }
 }
 for(const [txt,x,z] of annotations){
   const [u,v]=at(x,z);if(reserve(u,v,56,17))label(txt,u,v,11,'#4b463a')
 }
 if(flags.labels&&flags.roads&&k>.24){
    for(const [name,,,p] of data.roads){
       const i=Math.floor(p.length/4)*2,[u,v]=at(p[i],p[i+1])
       if(reserve(u,v,Math.min(160,name.length*6+8),21))label(name,u,v,10,'#644b26')
    }
 }
 if(k>.027){
  for(const [x,z,h] of notes){
    const [u,v]=at(x,z)
    if(reserve(u,v,108,62))label(String(h),u,v,10,'#715137','#faf5dcc9')
  }
 }
 if(k<.055){
   for(const [name,x,z] of [['西 部 山 脉',-12200,-10300],['东 部 高 地',11950,5000],['南 部 群 岛',-9800,19800],['北 部 海 峡',6500,-19300]]){
     const [u,v]=at(x,z)
     if(reserve(u,v,98,18))label(name,u,v,12,'#334f43','#fffde3bc')
   }
 }
}
let collection=null
function clearCollection(){
 collection=null;$('catalog').href='/catalog';$('catalog').textContent='图鉴'
 if(location.search.includes('asset='))history.replaceState(null,'',location.pathname)
}
function drawCollection(){
 if(!collection)return
 const {bins,all,points}=collection
 if(!all)return
 const [x0,z0]=world(-5,-5),[x1,z1]=world(W+5,H+5)
 ctx.save();ctx.fillStyle='#bc3818';ctx.strokeStyle='#fffbed';ctx.lineWidth=1.25
 for(const {x,z,ids} of bins){
  if(x+512<x0||z+512<z0||x>x1||z>z1)continue
  const dense=k<.09&&ids.length>12
  if(dense){
   const [u,v]=at(x+256,z+256)
   ctx.globalAlpha=.74;ctx.beginPath();ctx.arc(u,v,Math.min(9,Math.max(1.5,k*128),Math.sqrt(ids.length)*.63),0,Math.PI*2);ctx.fill()
   continue
  }
  ctx.globalAlpha=.94
  for(const j of ids){
   const a=points[j*2],b=points[j*2+1]
   if(a<x0||b<z0||a>x1||b>z1)continue
   const [u,v]=at(a,b)
   ctx.beginPath();ctx.arc(u,v,k>.16?4:2.8,0,Math.PI*2);ctx.fill();ctx.stroke()
  }
 }
 ctx.restore()
}
function locate(j){
 const {a,points,tab}=collection
 const u=points[2*j],v=points[2*j+1]
 sel=[u,v]
 const link='/catalog#'+a.id+'-'+(j+1)+'-'+tab
 $('catalog').href=link
 card('#'+a.id+'　'+a.name,'位置 '+(j+1).toLocaleString()+' / '+a.n.toLocaleString()+'　·　'+coords(u,v),'<div class="row"><a class="assetlink" href="'+link+'">查看此物件 ↗</a><button id="distribution">同类分布</button></div>')
 $('distribution').hidden=a.n<2
 $('distribution').onclick=overview
 read(u,v);render()
}
function overview(){
 const {a,bounds,tab}=collection
 collection.all=true;sel=null
 const [l,t,r,b]=bounds
 k=Math.min(W*.77/Math.max(r-l,170),H*.69/Math.max(b-t,170));constrain()
 cx=(l+r)/2;cz=(t+b)/2
 card('#'+a.id+'　'+a.name,a.n.toLocaleString()+' 处 · 红点表示位置，远景密集点合并显示。放大后点选单个物件。','<div class="row"><a class="assetlink" href="'+$('catalog').href+'">返回图鉴 ↗</a><button id="removeAsset">隐藏分布</button></div>')
 $('removeAsset').onclick=()=>{clearCollection();closeInfo()}
 render()
}
function selectAsset(x,y){
 if(!collection?.all)return false
 const {bins,points}=collection
 let nearest=14,id=-1,group
 const [u,v]=world(x,y)
 for(const bin of bins){
  const {x:a,z:b,ids}=bin
  if(Math.abs(u-a-256)>256+14/k||Math.abs(v-b-256)>256+14/k)continue
  if(k<.09&&ids.length>12){
   const d=Math.hypot(u-a-256,v-b-256)*k
   if(d<nearest){nearest=d;group=bin;id=-1}
   continue
  }
  for(const j of ids){
   const d=Math.hypot(points[2*j]-u,points[2*j+1]-v)*k
   if(d<nearest){id=j;nearest=d;group=null}
  }
 }
 if(group){cx=group.x+256;cz=group.z+256;k=Math.min(W,H)/690;closeInfo();render();return true}
 if(id<0)return false
 locate(id);return true
}
async function loadCollection(){
 const qs=new URLSearchParams(location.search)
 if(!qs.has('asset'))return
 const index=await (await fetch('/catalog/index.json')).json()
 const a=index.find(a=>a.id===Number(qs.get('asset')))
 if(!a?.n)return
 const tab=qs.get('tab')||'model',site=Number(qs.get('site'))
 const j=Number.isInteger(site)&&site>0&&site<=a.n?site-1:0
 const points=new Int16Array(await (await fetch('/catalog/'+a.id+'.pts.gz')).arrayBuffer())
 if(points.length!==a.n*2)throw Error('图鉴坐标缺失')
 const table=new Map()
 let l=edge,t=edge,r=-edge,b=-edge
 for(let i=0;i<a.n;i++){
  const u=points[2*i],v=points[2*i+1]
  l=Math.min(l,u);r=Math.max(r,u);t=Math.min(t,v);b=Math.max(b,v)
  const x=Math.floor(u/512)*512,z=Math.floor(v/512)*512,id=x*65536+z
  if(!table.has(id))table.set(id,{x,z,ids:[]})
  table.get(id).ids.push(i)
 }
 if(!location.search.includes('asset='))return
 collection={a,points,bins:[...table.values()],bounds:[l,t,r,b],tab:/^(model|native|side|top)(-far)?$/.test(tab)?tab:'model',all:false}
 $('catalog').textContent='图鉴';$('catalog').href='/catalog#'+a.id+'-'+(j+1)+'-'+collection.tab
 if(qs.get('all')==='1')overview()
 else{
  cx=points[2*j];cz=points[2*j+1]
  k=Math.min(W,H)/(a.cat==='道路设施'||a.cat==='机场'?510:186)
  constrain();locate(j)
 }
}

function paint(){
 if(!base)return
 if(editing)Editor.flush()
 constrain()
 ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,W,H)
 const [left,top]=at(-edge,-edge),side=span*k
 ctx.fillStyle='#dbe5d9';ctx.fillRect(0,0,W,H)
 ctx.lineWidth=1;ctx.strokeStyle='#5c856117';ctx.beginPath()
 for(let i=0;i<W;i+=32){ctx.moveTo(i,0);ctx.lineTo(i,H)}
 for(let i=0;i<H;i+=32){ctx.moveTo(0,i);ctx.lineTo(W,i)}ctx.stroke()
 ctx.shadowColor='#112f332f';ctx.shadowBlur=20;ctx.fillStyle='#ddd';ctx.fillRect(left,top,side,side);ctx.shadowBlur=0
 ctx.drawImage(flags.forest?base:plain,.5,.5,N-1,N-1,left,top,side,side)
 ctx.save();ctx.translate(W/2-cx*k,H/2-cz*k);ctx.scale(k,k)
 ctx.beginPath();ctx.rect(-edge,-edge,span,span);ctx.clip()
 drawShore()
 const notes=drawContours()
 annotations=[];vectors();Editor.buildings()
 if(A&&B){
   const p=path([...A,...B]);line(p,'#fffee8',5/k);line(p,'#a53f20',2.6/k)
 }
 ctx.restore()
 ctx.strokeStyle='#617461a3';ctx.lineWidth=1.1;ctx.strokeRect(left,top,side,side)
 lettering(notes)
 drawCollection()
 Editor.draw()
 for(const [pnt,n] of [[A,'A'],[B,'B'],[sel,'+']])if(pnt){
    const [x,y]=at(...pnt);ctx.beginPath();ctx.arc(x,y,10,0,Math.PI*2)
    ctx.fillStyle='#aa4323';ctx.fill();ctx.lineWidth=2;ctx.strokeStyle='#fff';ctx.stroke()
    ctx.fillStyle='#fff';ctx.font='bold 13px '+mono;ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(n,x,y)
 }
 const m=(W<550?64:105)/k
 const value=[1,2,5,10,20,50,100,200,500,1000,2000,5000,10000,20000].filter(v=>v<=m).at(-1)||1
 $('bar').textContent=distance(value);$('rule').style.width=(value*k)+'px'
 if(initial){initial=false;read(0,0)}
}
function distance(d){return d>=1000?+(d/1000).toFixed(2)+' km':Math.round(d)+' m'}
function probe(x,z,title){
 closeInfo();sel=[x,z]
 const {h,water,trees}=sample(x,z)
 const urbanRiver=x>1280&&x<3900&&z>-3000&&z< -2100&&Plan.inside(riverBoundary,x,z)
 let kind=urbanRiver?'河流 · 滨河水道':water?Plan.waterKind(grid,Plan.index(x,z)):trees>1?'林地':h>2300?'高山地带':h>700?'山地':h>100?'丘陵':'低地'
 let more=''
 if(flags.roads)for(const [name,,w,p] of data.roads){
   for(let i=2;i<p.length;i+=2){
    let X=p[i]-p[i-2],Z=p[i+1]-p[i-1],dx=x-p[i-2],dz=z-p[i-1]
    const f=clamp((dx*X+dz*Z)/(X*X+Z*Z||1),0,1)
    if(Math.hypot(dx-X*f,dz-Z*f)<w*.5+Math.min(5,3/k)){
       kind=name;more='路宽约 '+w+' 米。';break
    }
   }
 }
 if(flags.house){
   let high=-1
   for(const [u,v,w,d,r,H] of data.blocks){
      const a=x-u,b=z-v,s=Math.sin(r),c=Math.cos(r)
      if(Math.abs(a*c+b*s)<=w*.5&&Math.abs(b*c-a*s)<=d*.5&&H>high){
         high=H;kind=x<0?'湖畔木屋':H>38?'城市高楼':'建筑轮廓'
         more='轮廓约 '+Math.round(w)+' × '+Math.round(d)+' 米，估算高度 '+Math.round(H)+' 米。'
      }
   }
   const plot=Editor.lookup(x,z)
   if(plot){kind=plot.name+' · '+plot.type;more=plot.floors+' 层，约 '+Math.round(plot.w)+' × '+Math.round(plot.d)+' 米。'+(plot.relief>2?'坡地台基 · 高差 '+plot.relief.toFixed(1)+' 米。':'')}
 }
 if(flags.air)for(const [u,v,w,d] of data.field)if(Math.abs(x-u)<=w&&Math.abs(z-v)<=d){
    kind='主机场 · 跑道';more='长 '+d*2+' 米，宽 '+w*2+' 米。'
 }
 card(title||kind,more+(water?'水面 ':'地表海拔 ')+h.toFixed(1)+' 米。','<div class="row"><b>'+coords(x,z)+'</b><button id="near">放大此处</button></div>')
 $('near').onclick=()=>{cx=x;cz=z;k=Math.max(k*2,.25);constrain();read(x,z);render()};render()
}
function chart(){
 const dx=B[0]-A[0],dz=B[1]-A[1],len=Math.hypot(dx,dz),n=clamp(Math.ceil(len/16),64,5000)
 const pts=Array.from({length:n+1},(_,i)=>sample(A[0]+dx*i/n,A[1]+dz*i/n).h)
 const max=Math.max(...pts),min=Math.min(...pts),diff=pts[n]-pts[0],az=(Math.atan2(dx,-dz)*180/Math.PI+360)%360
 card(distance(len)+'　'+(len<.01?'—':az.toFixed(1)+'°'),'最高 '+Math.round(max)+' m　最低 '+Math.round(min)+' m　高差 '+(diff>0?'+':'')+Math.round(diff)+' m',
 '<canvas id="profile" width="560" height="210"></canvas><div class="row"><b>A '+Math.round(pts[0])+' m　B '+Math.round(pts[n])+' m</b><button id="again">重新测量</button></div>')
 const g=$('profile').getContext('2d'),top=Math.max(20,Math.ceil(max/20)*20)
 g.beginPath();g.moveTo(0,196);pts.forEach((h,i)=>g.lineTo(i/n*560,195-175*h/top));g.lineTo(560,196)
 g.strokeStyle='#185f50';g.lineWidth=3;g.stroke();g.lineTo(0,196);g.fillStyle='#94be9c';g.fill()
 g.fillStyle='#397f92';g.fillRect(0,196,560,3)
 $('again').onclick=startMeasure
}
function startMeasure(){
 closeInfo();measuring=true;buttonStates();drawer(false);$('note').hidden=false;$('note').textContent='在地图上点选起点 A，再点终点 B'
}
function pick(x,y){
 if(!measuring&&selectAsset(x,y))return
 const [u,v]=world(x,y)
 if(!measuring)for(const h of hits)if(Math.abs(h.mx-x)<=h.width/2+3&&Math.abs(h.my-y)<=h.height/2+4){
    if(h.id<0)probe(h.x,h.z,h.name);else go(h.id);return
 }
 if(!inside(u,v))return
 if(measuring){
   if(!A||B){A=[u,v];B=null;I.hidden=true;$('note').hidden=false;$('note').textContent='选择终点 B'}
   else{B=[u,v];$('note').hidden=true;chart()}
   render()
 }else probe(u,v)
}

const pointers=new Map()
let owned=false
let down=null,dragged=false
function point(e){const r=el.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]}
function gesture(){
 const [a,b]=pointers.values()
 return b?[(a[0]+b[0])/2,(a[1]+b[1])/2,Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1]))]:[...a,1]
}
el.onpointerdown=e=>{
 if($('drawer').classList.contains('open')){drawer(false);return}
 el.setPointerCapture(e.pointerId)
 const p=point(e);pointers.set(e.pointerId,p)
 if(pointers.size===1){
    down=p;dragged=false
    owned=editing&&Editor.begin(p,e)
    if(owned)return
 }else{
    if(owned){Editor.end(p,false);owned=false}
    dragged=true
 }
 el.classList.add('drag')
}
el.onpointermove=e=>{
 const p=point(e)
 if(editing)Editor.hover(p,e)
 if(pointers.has(e.pointerId)){
    if(owned){pointers.set(e.pointerId,p);Editor.drag(p);return}
    const [x,y,w]=gesture()
    pointers.set(e.pointerId,p)
    const [u,v,q]=gesture()
    if(Math.hypot(p[0]-down[0],p[1]-down[1])>4)dragged=true
    if(dragged){
       zoom(q/w,x,y);cx+=(x-u)/k;cz+=(y-v)/k;constrain();render()
    }
 }
 read(...world(...p))
}
el.onpointerup=el.onpointercancel=el.onlostpointercapture=e=>{
 if(!pointers.delete(e.pointerId))return
 if(!pointers.size){
   el.classList.remove('drag')
   if(owned){owned=false;Editor.end(point(e),e.type==='pointerup');return}
   if(!dragged&&e.type==='pointerup')pick(...point(e))
 }
}
el.ondblclick=e=>{if(!measuring&&!(editing&&Editor.active())){closeInfo();zoom(2,...point(e))}}
el.addEventListener('wheel',e=>{e.preventDefault();zoom(Math.exp(-clamp(e.deltaY*(e.deltaMode?15:1),-200,200)*.006),...point(e))},{passive:false})
$('step').onchange=()=>{flags.contour=$('l-contour').checked=true;render()}
$('in').onclick=()=>zoom(1.65)
$('out').onclick=()=>zoom(1/1.65)
$('home').onclick=()=>{clearCollection();drawer(false);closeInfo();cx=cz=0;k=minK;read(0,0);render()}
$('measure').onclick=()=>{if(editing)Editor.pan();measuring?closeInfo():startMeasure()}
$('menu').onclick=()=>drawer(!$('drawer').classList.contains('open'))
$('help').onclick=()=>$('guide').showModal()
$('done').onclick=()=>$('guide').close()
el.onkeydown=e=>{
 const arrows={ArrowUp:[0,-1],ArrowDown:[0,1],ArrowLeft:[-1,0],ArrowRight:[1,0]}
 if(e.key in arrows){
   const [a,b]=arrows[e.key];cx+=a*95/k;cz+=b*95/k;e.preventDefault();render()
 }else if(e.key==='+'||e.key==='=')zoom(1.55)
 else if(e.key==='-')zoom(1/1.55)
 else if(e.key==='0')$('home').click()
 else if(e.key==='Escape')closeInfo()
}
async function unpack(b64){
 const raw=atob(b64),bytes=new Uint8Array(raw.length)
 for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i)
 const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
 return new Uint8Array(await new Response(stream).arrayBuffer())
}
async function start(){
 const payload=$('packed')
 const [g,v,shore]=await Promise.all(JSON.parse(payload.textContent).map(unpack))
 payload.remove()
 if(g.length!==N*N*4)throw Error('地图数据不完整')
 grid=g;data=JSON.parse(new TextDecoder().decode(v))
 const stageBytes=atob(data.stages)
 const levels=new Uint16Array(stageBytes.length/2)
 for(let i=0;i<levels.length;i++)levels[i]=stageBytes.charCodeAt(2*i)+256*stageBytes.charCodeAt(2*i+1)
 riverBoundary=[...data.river.map(r=>r.slice(0,2)),...data.river.slice().reverse().map(r=>r.slice(2))]
 Plan.loadStages(levels);delete data.stages
 const streets=Plan.streets(data.lanes)
 Plan.loadDistrict(Uint8Array.from(atob(data.districtMask),ch=>ch.charCodeAt(0)),streets,data.quay);delete data.districtMask
 data.roads.push(...streets)
 const sections=streets.flatMap(([,,,p])=>Array.from({length:p.length/2-1},(_,i)=>[p.slice(i*2,i*2+2),p.slice(i*2+2,i*2+4)]))
 const extraM=sections.reduce((sum,[[x,z],[u,v]])=>sum+Math.hypot(x-u,z-v),0)
 $('roadKm').textContent=((data.cityRoadM+extraM)/1000).toFixed(2)
 data.trees=data.trees.filter(([x,z])=>x<850||x>3100||z<-2350||z>100||!sections.some(([a,b])=>Plan.dist(x,z,a,b)<7))
 for(const road of data.roads){
   const p=road[3];road.shape=path(p);road.radius=0
   for(let j=2;j<p.length;j+=2)road.radius=Math.max(road.radius,Math.hypot(p[j]-p[0],p[j+1]-p[1]))
 }
 indexShore(shore);terrain();sites();size();new ResizeObserver(size).observe(stage);$('loading').remove()
 Editor.init()
 if(location.hash==='#ridge')go(7)
 if(location.hash==='#harbour')go(2)
 if(location.protocol==='file:'){$('catalog').hidden=true;$('catalogRow').hidden=true}
 else loadCollection().catch(()=>card('物件位置读取失败','请返回图鉴重试。',''))
}
start().catch(e=>{$('loading').textContent='地图未载入，请使用新版 Safari 或 Chrome 打开。'+e.message;console.error(e)})

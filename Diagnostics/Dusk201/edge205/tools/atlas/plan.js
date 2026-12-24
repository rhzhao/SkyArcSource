// Atlas v1. Shared deterministic grid and zoning calculations, in metres.
// The offline compiler uses this same source without a DOM.
const Plan=(()=>{
const N=3073,S=16,E=24576,count=N*N,format='skyarc.map-plan/1'
const kinds=[
 ['residential','低层住宅','#dc7131',2,4,15,12,36],
 ['apartments','公寓街区','#bf483c',5,12,24,17,48],
 ['business','商务高楼','#6353af',16,38,30,26,68],
 ['retail','商铺街市','#bd427b',1,4,18,12,35],
 ['hotel','滨海酒店','#057e88',4,15,33,21,63],
 ['public','公共建筑','#275da7',2,6,36,24,72],
 ['industry','工业仓储','#725341',1,3,52,32,89],
 ['village','渔村民居','#538024',1,3,11,9,31],
 ['lodge','山地旅舍','#905829',1,4,22,13,44],
 ['park','公园留白','#168552',0,0,0,0,0]
].map(([id,title,color,min,max,w,d,spacing],index)=>({id,title,color,min,max,w,d,spacing,index}))
const kind=id=>kinds.find(t=>t.id===id)
const clamp=(n,a,b)=>Math.min(b,Math.max(a,n))
const index=(x,z)=>Math.round((x+E)/S)+N*Math.round((z+E)/S)
const coord=i=>[(i%N)*S-E,Math.floor(i/N)*S-E]
const bed=(g,i)=>g[4*i]+g[4*i+1]*256
const fixed=(g,i)=>!!(g[4*i+2]&16)
// Height locks protect the entire waterfront against sculpting. For new
// low-rise infill, test the real reserved parcels at their native 8 m pitch.
let district
function loadDistrict(bytes,streets,quay){
 // Rasterize the small piers, beach huts and promenade in the same grid.
 for(const [x,z,w,d,angle] of quay){
  const c=Math.cos(angle),s=Math.sin(angle),r=Math.hypot(w,d)/2+8
  for(let j=Math.floor((z-r+5440)/8);j<=Math.floor((z+r+5440)/8);j++)
   for(let i=Math.floor((x-r)/8);i<=Math.floor((x+r)/8);i++){
    const a=i*8+4-x,b=j*8-5436-z
    if(Math.abs(c*a+s*b)>w*.5+5.7||Math.abs(c*b-s*a)>d*.5+5.7)continue
    const bit=j*512+i
    bytes[bit>>3]|=1<<(bit&7)
   }
 }
 for(const [, ,width,path] of streets){
  const pts=[]
  for(let i=0;i<path.length;i+=2)pts.push(path.slice(i,i+2))
  for(let i=1;i<pts.length;i++){
   const [x,z,u,v]=bounds([pts[i-1],pts[i]])
   for(let j=Math.floor((z+5428)/8);j<=Math.floor((v+5452)/8);j++)
    for(let k=Math.floor((x-12)/8);k<=Math.floor((u+12)/8);k++){
     if(dist(8*k+4,8*j-5436,pts[i-1],pts[i])>width/2+5.7)continue
     const bit=j*512+k
     bytes[bit>>3]|=1<<(bit&7)
    }
  }
 }
 if(bytes.length!==98304)throw Error('街区占地数据不完整')
 district=bytes
}
function streets(text){
 return text.trim().split('\n').map(row=>{
  const [name,...xy]=row.trim().split(/\s+/)
  return [name,0,8,xy.map(Number)]
 })
}
function reservedLot(x,z,w,d,yaw){
 const c=Math.cos(yaw),s=Math.sin(yaw),half=w/2+1.9,deep=d/2+1.9
 const a=Math.abs(c),b=Math.abs(s),rx=a*half+b*deep,rz=b*half+a*deep
 for(let j=Math.floor((z-rz+5440)/8);j<=Math.floor((z+rz+5440)/8);j++)
  for(let i=Math.floor((x-rx)/8);i<=Math.floor((x+rx)/8);i++){
   const bit=i+512*j
   if(!(district[bit>>3]&(1<<(bit&7))))continue
   const u=i*8+4-x,v=j*8-5436-z
   if(Math.abs(c*u+s*v)<=half+4*(a+b)&&Math.abs(c*v-s*u)<=deep+4*(a+b))return true
  }
 return false
}
function siteHeight(g,x,z){
 const u=(x+E)/S,v=(z+E)/S,a=u%1,b=v%1,i=Math.floor(u)+N*Math.floor(v)
 return a+b<=1?baseOf(g,i)*(1-a-b)+baseOf(g,i+1)*a+baseOf(g,i+N)*b:
  baseOf(g,i+1)*(1-b)+baseOf(g,i+N)*(1-a)+baseOf(g,i+N+1)*(a+b-1)
}
// Basin 3 has a variable level, stored in eighths of a metre on the native grid.
let stages
function loadStages(values){
 if(values.length!==929*481)throw Error('河道水位数据不完整')
 stages=values
}
const level=(g,i)=>{
 const id=(g[4*i+2]>>2)&3
 if(id===3)return stages[(Math.floor(i/N)-848)*929+i%N-1936]/8
 return id===2?1264:id===1?738:0
}
const set=(g,i,q)=>{
 const b=4*i, y=level(g,i)
 g[b]=q;g[b+1]=q>>8;g[b+2]=(g[b+2]&252)|(q<=(y+512)*8?(y?2:1):0)
}
const baseOf=(g,i)=>bed(g,i)/8-512
// Basin bits identify the source of the stage, independently of bed edits.
// The estuary continues below the last positive stage to the open coast.
function waterKind(g,i){
 if(!(g[4*i+2]&3))return ''
 const basin=g[4*i+2]>>2&3
 if(basin===3)return '河流'
 if(basin)return '湖泊'
 const x=i%N*S-E,z=Math.floor(i/N)*S-E
 return x>=17800&&x<20400&&z>=-8600&&z<=-6700?'河流':'海洋'
}
function area(p){
 let s=0
 for(let j=p.length-1,i=0;i<p.length;j=i++)s+=p[j][0]*p[i][1]-p[j][1]*p[i][0]
 return Math.abs(s/2)
}
function bounds(p){
 let a=E,b=E,c=-E,d=-E
 for(const [x,z] of p){a=Math.min(a,x);b=Math.min(b,z);c=Math.max(c,x);d=Math.max(d,z)}
 return [a,b,c,d]
}
function inside(p,x,z){
 let yes=false
 for(let j=p.length-1,i=0;i<p.length;j=i++){
  const [a,b]=p[i],[c,d]=p[j]
  if((b>z)!==(d>z)&&x<(c-a)*(z-b)/(d-b)+a)yes=!yes
 }
 return yes
}
function dist(x,z,[a,b],[c,d]){
 const dx=c-a,dz=d-b,t=clamp(((x-a)*dx+(z-b)*dz)/(dx*dx+dz*dz||1),0,1)
 return Math.hypot(a+t*dx-x,b+t*dz-z)
}
const cross=([a,b],[c,d],[e,f])=>(c-a)*(f-b)-(d-b)*(e-a)
function valid(p){
 if(!Array.isArray(p)||p.length<3||p.length>192)return false
 if(!p.every(pt=>Array.isArray(pt)&&pt.length===2&&pt.every(v=>Number.isFinite(v)&&Math.abs(v)<=E)))return false
 if(area(p)<400)return false
 for(let i=0;i<p.length;i++){
  const a=p[i],b=p[(i+1)%p.length]
  if(Math.hypot(a[0]-b[0],a[1]-b[1])<2)return false
  for(let j=i+2;j<p.length;j++){
   if(!i&&j+1===p.length)continue
   const c=p[j],d=p[(j+1)%p.length]
   if(Math.max(a[0],b[0])<Math.min(c[0],d[0])||Math.max(a[1],b[1])<Math.min(c[1],d[1])||
      Math.min(a[0],b[0])>Math.max(c[0],d[0])||Math.min(a[1],b[1])>Math.max(c[1],d[1]))continue
   if(cross(a,b,c)*cross(a,b,d)<=0&&cross(c,d,a)*cross(c,d,b)<=0)return false
  }
 }
 return true
}
const title=t=>typeof t==='string'&&t.trim().length>0&&t.length<=48&&!/[\x00-\x1f]/.test(t)
const int=(x,min,max)=>Number.isInteger(x)&&x>=min&&x<=max
const limit=750000
function validate(doc,hash,grid){
 if(doc?.format!==format||doc?.base!==hash||doc?.grid?.stepM!==S||doc.grid?.size!==N||doc.grid?.offsetM!==-512||doc.grid?.unitsPerM!==8)throw Error('文件版本或底图不一致，请选用这版地图导出的 JSON')
 if(!title(doc.name)||!Array.isArray(doc.zones)||doc.zones.length>128)throw Error('项目名称或规划区数量无效')
 let vertices=0
 const zones=doc.zones.map((r,i)=>{
  const t=kind(r?.kind)
  if(!t||!title(r.name)||!int(r.density,5,100)||!int(r.angle,-90,90)||
     !int(r.min,t.w?1:0,t.w?80:0)||!int(r.max,r.min,t.w?80:0)||!valid(r.points))throw Error('第 '+(i+1)+' 个规划区的数据或边界无效')
  vertices+=r.points.length
  return {kind:r.kind,name:r.name,points:r.points,density:r.density,min:r.min,max:r.max,angle:r.angle}
 })
 if(vertices>4096||!Array.isArray(doc.heights)||doc.heights.length>limit)throw Error('规划点或高程段过多')
 const edits=new Map()
 let last=-1
 for(const row of doc.heights){
  if(!Array.isArray(row)||row.length<3||!int(row[0],0,N-1)||!int(row[1],0,N-1)||row.length-2+row[1]>N)throw Error('无效的高程行')
  let i=row[0]*N+row[1]
  for(const v of row.slice(2)){
   if(i<=last||!int(v,8*212,8*5012)||fixed(grid,i)||edits.size>=limit)throw Error('高程超出限制、重复或位于保护区')
   edits.set(i,v);last=i++
  }
 }
 return {zones,edits,name:doc.name}
}
function pack(base,name,edits,zones){
 const heights=[]
 let last=-2,row
 for(const i of [...edits.keys()].sort((a,b)=>a-b)){
  if(i!==last+1||i%N===0){row=[Math.floor(i/N),i%N];heights.push(row)}
  row.push(edits.get(i));last=i
 }
 return {format,base,name,grid:{stepM:S,size:N,offsetM:-512,unitsPerM:8,originXZ:[-E,-E],east:'X',south:'Z'},heights,zones}
}
function seed(i,j,l){
 let n=Math.imul(i,0x1b873593)^Math.imul(j,0x47a7c13d)^Math.imul(l,0x9e3779b9)
 return ()=>{n=(Math.imul(1664525,n)+1013904223)>>>0;return n/4294967296}
}
function generate(g,zones){
 // Fixed world cells and seeded jitter keep the same street rhythm when a
 // vertex moves. Intersecting zones give priority to the last drawn polygon.
 const key=(a,b)=>a*2048+b
 const result=zones.map(()=>[]), occupied=new Map(),status=zones.map(()=>({skipped:0,hillside:0,limited:false}))
 let total=0, attempts=0
 for(let i=zones.length-1;i>=0;i--){
  const z=zones[i],poly=z.points,t=kind(z.kind)
  if(!t.w)continue
  const rad=z.angle*Math.PI/180,cs=Math.cos(rad),sn=Math.sin(rad)
  const [a,b,c,d]=bounds(poly.map(([x,y])=>[cs*x+sn*y,-sn*x+cs*y]))
  const step=Math.max(t.spacing,Math.sqrt((c-a)*(d-b)/16000))
  if(step>t.spacing)status[i].limited=true
  const salt=t.index*412+71,limitPerZone=3000
  outer:for(let v=Math.floor(b/step);v<=Math.ceil(d/step);v++)for(let u=Math.floor(a/step);u<=Math.ceil(c/step);u++){
   if(total>=12000||result[i].length>=limitPerZone||++attempts>190000){status[i].limited=true;break outer}
   const r=seed(u,v,salt)
   if(r()*100>z.density)continue
   const A=step*(u+.21*(r()-.5)),B=step*(v+.21*(r()-.5)+.15*Math.sin(u*.55))
   const x=A*cs-B*sn,y=A*sn+B*cs
   if(!inside(poly,x,y))continue
   const w=t.w*(.8+.34*r()),d0=t.d*(.8+.34*r()),yaw=rad+.18*(r()-.5)+.066*Math.sin(u*.45)
   const infill=district&&(z.kind==='residential'||z.kind==='retail')&&x>=780&&x<=3680&&y>=-2460&&y<=430
   const radius=.5*Math.hypot(w,d0)+2
   const floor=z.min+Math.floor(r()*(z.max-z.min+1))
   if(poly.some((p,j)=>dist(x,y,p,poly[(j+1)%poly.length])<radius)||
      zones.slice(i+1).some(q=>inside(q.points,x,y)||q.points.some((p,j)=>dist(x,y,p,q.points[(j+1)%q.points.length])<radius)))continue
   const tx=Math.floor(x/64),tz=Math.floor(y/64)
   let conflict=false
   for(let q=tx-2;q<=tx+2;q++)for(let b=tz-2;b<=tz+2;b++){
    const group=occupied.get(key(q,b))
    if(group?.some(o=>(x-o.x)**2+(y-o.z)**2<(radius+o.radius)**2))conflict=true
   }
   if(conflict)continue
   // Check the whole foundation and one interpolation border against
   // existing pads, both airports and all bodies of water. Test relief on the footprint only.
   let hi=-Infinity,lo=Infinity
   if(infill){
    if(reservedLot(x,y,w,d0,yaw)){status[i].skipped++;continue}
    const c=Math.cos(yaw),s=Math.sin(yaw)
    for(const a of [-.6,0,.6])for(const b of [-.6,0,.6]){
     const q=siteHeight(g,x+c*w*a-s*d0*b,y+s*w*a+c*d0*b)
     if(q<4.5)conflict=true
     lo=Math.min(lo,q);hi=Math.max(hi,q)
    }

   }else for(let l=Math.floor((y-radius+E)/S);l<=Math.ceil((y+radius+E)/S);l++)
    for(let m=Math.floor((x-radius+E)/S);m<=Math.ceil((x+radius+E)/S);m++){
     const id=l*N+m,h=baseOf(g,id)
     if(fixed(g,id)||h-level(g,id)<2.3)conflict=true
     hi=Math.max(hi,h);lo=Math.min(lo,h)
    }
   if(conflict){status[i].skipped++;continue}
   // Wider buildings sample interior ridges as well as corners. The native
   // foundation repeats these local samples and fits a raised terrace.
   const c=Math.cos(yaw),s=Math.sin(yaw),nx=Math.max(2,Math.ceil(w/6)),nz=Math.max(2,Math.ceil(d0/6))
   lo=Infinity;hi=-Infinity
   for(let j=0;j<=nz;j++)for(let a=0;a<=nx;a++){
    const dx=w*(a/nx-.5),dz=d0*(j/nz-.5)
    const X=x+c*dx-s*dz,Z=y+s*dx+c*dz
    const h=siteHeight(g,X,Z)
    if(!Number.isFinite(h)||h<level(g,index(X,Z))+.9)conflict=true
    lo=Math.min(lo,h);hi=Math.max(hi,h)
   }
   if(conflict){status[i].skipped++;continue}
   if(hi-lo>2)status[i].hillside++
   const o={x,z:y,w,d:d0,yaw,floors:floor,kind:t.index,radius,zone:i,relief:hi-lo}
   result[i].push(o);total++
   const id=key(tx,tz)
   if(!occupied.has(id))occupied.set(id,[])
   occupied.get(id).push(o)
  }
 }
 function lookup(x,z,pad=0){
  const tx=Math.floor(x/64),tz=Math.floor(z/64)
  for(let a=tx-1;a<=tx+1;a++)for(let b=tz-1;b<=tz+1;b++){
   const group=occupied.get(key(a,b))
   if(!group)continue
   for(const q of group){
    const u=x-q.x,v=z-q.z,c=Math.cos(q.yaw),s=Math.sin(q.yaw)
    if(Math.abs(c*u+s*v)<=q.w/2+pad&&Math.abs(c*v-s*u)<=q.d/2+pad)return q
   }
  }
 }
 return {result,status,total,lookup}
}
return {N,E,S,waterKind,loadStages,loadDistrict,streets,kind,kinds,index,coord,bed,set,baseOf,fixed,level,area,bounds,dist,inside,valid,validate,pack,limit,generate}
})()


import {isDeck} from './parkway.js'
import {F} from './urbanMaterial.js'
import {dist,offset} from './urbanPlan.js'
import {steel,metal,ink,stone,wood,pearl,aqua,oxide,sand} from './urbanSkyline.js'

const warm=[1,.79,.44],sides=[-1,1]
const key=(x,z)=>Math.floor(x/32)*4096+Math.floor(z/32)
// Find T junctions and crossings in the centreline data. Raise both
// approaches to the higher road at each crossing on sloping terrain.
function connect(routes){
  const cells=new Map(),junctions=[]
  for(const road of routes){
    const {path}=road
    for(const p of path){
      const k=key(p.x,p.z)
      for(const dx of [-4096,0,4096])for(const dz of [-1,0,1]){
        const items=cells.get(k+dx+dz)
        if(items)for(const {q,other} of items){
          if(other===road)continue
          const d=dist(p,q)
          if(d>24)continue
          if(d<road.width*.5+4)q.open=true
          if(d<other.width*.5+4)p.open=true
          if(d>5.6)continue
          const last=road.junctions.find(v=>Math.abs(v.index-p.index)<4)
          if(last)continue
          const y=Math.max(p.y,q.y)
          const joint={x:(q.x+p.x)*.5,z:(p.z+q.z)*.5,y}
          for(const [a,b] of [[p,road],[q,other]]){
            b.junctions.push(a)
            for(let i=-4;i<=4;i++){
              const n=b.path[a.index+i]
              if(n)n.y=Math.max(n.y,y-Math.max(0,Math.abs(i)-1)*.52)
            }
          }
          junctions.push(joint)
        }
      }
      if(!cells.has(k))cells.set(k,[])
      cells.get(k).push({q:p,other:road})
    }
  }
  return junctions
}

function furnishings({fine:s},p,side,road,style){
  const w=road.width*.5,k=side
  function part(dx,dy,dz,a,h,b,c,mode=0){
    const d=k*(w+dx)
    s(p.x+p.nx*d-p.nz*dz,p.y+dy,p.z+p.nz*d+p.nx*dz,a,h,b,c,mode,'box',p.yaw)
  }
  if(style==='signal'){
    part(1.2,3.27,0,.235,6.34,.235,metal)
    part(-1.55,6.38,0,5.9,.225,.245,steel)
    part(-3.8,5.51,0,.74,1.92,.35,ink)
    part(-3.8,5.51,-k*.194,.65,1.85,.088,ink,k>0?F.signalZ:F.signalX)
    part(.77,3.01,-k*.16,1.41,.59,.126,aqua,F.banner)
    return
  }
  if(style==='stop'){
    part(1.66,3.46,0,3.08,.208,8.92,aqua)
    part(.166,3.34,0,.154,.185,8.96,warm,F.lamp)
    part(2.92,1.78,0,.129,3.1,8.89,steel,F.glass)
    for(const i of sides){
      part(1.66,1.76,i*4.36,2.65,3.06,.119,stone,F.glass)
      part(.35,1.76,i*4.33,.148,3.1,.146,steel)
      part(2.14,.48,i*2.18,.588,.711,.204,metal)
    }
    part(2.19,.878,0,.788,.184,5.46,wood)
    part(2.47,1.31,0,.111,.734,5.44,wood)
    part(.51,1.97,5.33,.126,3.62,.166,metal)
    part(.51,3.49,5.33,.138,.844,.91,oxide,F.banner)
    return
  }
  const h=road.rank===2?9.13:6.31
  part(.78,.58,0,.451,.836,.45,steel)
  part(.78,h*.52,0,.168,h,.17,metal)
  part(-.48,h,0,2.78,.192,.215,steel)
  part(-1.74,h-.11,0,.89,.357,.456,ink)
  part(-1.74,h-.304,0,.798,.102,.411,warm,F.lamp)
  if(road.rank===2)part(1.4,5.38,.11,1.25,2.142,.064,k===1?aqua:oxide,F.banner)
}
export function buildRoads(fabric,plan,segments,urban,ground,random,parked){
  const {add:b,fine:s,fitting:fit,ribbon,canal}=fabric,{routes,river}=plan
  const rand=random(734123)
  const junctions=connect(routes)
  const stats={links:routes.length,junctions:junctions.length,signals:0,lamps:0,shelters:0,
    length:0,bends:0,slanted:0,sections:0,exits:0,feederLength:0,riverLength:Math.round(river.at(-1).d)}
  canal(river)
  for(let i=1;i<river.length;i++){
    const p=river[i],prev=river[i-1]
    for(const k of sides){
      const a=offset(p,k*(p.half+.42)),q=offset(prev,k*(prev.half+.42)),yaw=Math.atan2(q.x-a.x,q.z-a.z)
      const x=(q.x+a.x)*.5,z=(q.z+a.z)*.5,l=dist(q,a)
      b(x,22.61,z,.83,1.08,l+.16,sand,0,'box',yaw)
      const dry=!routes.some(r=>r.bridge&&r.path.some(v=>dist(v,a)<16))
      if(!dry)continue
      s(x,23.95,z,.093,.136,l+.14,metal,0,'box',yaw)
      for(const j of [0,.5])s(x+(a.x-x)*j*2,23.46,z+(a.z-z)*j*2,.122,1.06,.122,metal)
      if(i%4===0){
        const t=offset(p,k*(p.half+13))
        urban.push(t.x,22,t.z,10+rand()*7)
      }
      if(i%9===3){
        const t=offset(p,k*(p.half+4))
        s(t.x,22.98,t.z,.88,.86,3.8,wood,0,'box',yaw)
        s(t.x+.4*k*Math.cos(yaw),23.51,t.z-.4*k*Math.sin(yaw),.15,.71,3.77,wood,0,'box',yaw)
      }
    }
  }
  Object.defineProperty(segments,'river',{value:river})
  for(const [id,road] of routes.entries()){
    const {path,width,rank,bridge}=road
    stats.length+=road.length
    if(road.branch||rank===0){stats.exits++;stats.feederLength+=road.length}
    const walk=rank===2?4.6:rank===1?3.14:1.97
    let bend=0
    for(let i=1;i<path.length;i++){
      const a=path[i-1],p=path[i],x=(p.x+a.x)/2,z=(p.z+a.z)/2
      const y=(p.y+a.y)/2,l=dist(a,p),angle=Math.atan2(p.x-a.x,p.z-a.z)
      segments.push([a.x,a.z,p.x,p.z,rank])
      stats.sections++
      if(Math.min(Math.abs(p.nx),Math.abs(p.nz))>.174)stats.slanted++
      bend+=Math.abs(Math.asin(Math.min(1,Math.max(-1,a.nx*p.nz-a.nz*p.nx))))
      const foundation=y-ground(x,z)
      if((foundation>1.02||bridge)&&!isDeck(road,p)){
        const d=bridge?1.02:foundation+2.2
        b(x,y-d*.5-.24,z,width+2*walk-.16,d,l+.41,bridge?steel:stone,0,'box',angle,0,-Math.atan2(p.y-a.y,l))
      }
      if(p.open)continue
      if(!bridge&&i%4===1&&rank>0){
        for(const k of sides){
          const u=offset(p,k*(width*.5-.23))
          fit(u.x,p.y+.041,u.z,.41,.082,.832,metal,0,'drain',p.yaw)
        }
      }
      if(bridge){
        for(const k of sides){
          const off=k*(width*.5+walk-.31)
          const X=x+off*Math.cos(angle),Z=z-off*Math.sin(angle),tilt=-Math.atan2(p.y-a.y,l)
          b(X,y+.41,Z,.687,.81,l+.25,pearl,0,'box',angle,0,tilt)
          s(X,y+1.5,Z,.145,.155,l+.24,metal,0,'box',angle,0,tilt)
          s(X,y+1.11,Z,.16,.84,.17,steel)
          if(i%6===0)b(X,y+1.75,Z,.458,.449,.433,warm,F.lamp,'drum')
        }
        continue
      }
      const atStop=rank>0&&road.junctions.some(q=>Math.abs(q.index-i)===3)
      if(atStop){
        p.crossing=true
        furnishings(fabric,p,1,road,'signal');stats.signals++
        continue
      }
      const side=(i+id)&1?1:-1
      if(i%(rank>0?5:8)===1){
        furnishings(fabric,p,side,road,'lamp');stats.lamps++
      }
      if(!isDeck(road,p)&&rank&&i%39===9&&!path[i-1].open&&!path[i+1]?.open){
        furnishings(fabric,p,-side,road,'stop');stats.shelters++
        continue
      }
      if(i%3===1&&i<path.length-2){
        const a=offset(p,side*(width*.5+walk-.71))
        if(p.y-ground(a.x,a.z)<1.6&&!p.open)urban.push(a.x,p.y+.09,a.z,6.5+rand()*7.5)
      }
      if(rank===2||road.hillside||i<3||i>path.length-4||p.y>30||path[i+1].open||path[i-1].open)continue
      for(const k of sides){
        if(rand()>(rank?.42:.20))continue
        const u=offset(p,k*(width*.5-1.06))
        parked.push({x:u.x,y:p.y,z:u.z,yaw:p.yaw+(k>0?Math.PI:0),type:[0,0,4,5,7,9,11][Math.floor(rand()*7)],
          tint:[stone,oxide,steel,aqua,pearl,ink][Math.floor(rand()*6)]})
      }
    }
    if(bend>.057)stats.bends++
    ribbon(path,width,0,[26,25,24][rank],walk)
  }
  stats.length=Math.round(stats.length);stats.feederLength=Math.round(stats.feederLength)
  return stats
}

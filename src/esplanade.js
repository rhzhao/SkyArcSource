// The bay road is drawn in world space. Every deck vertex and car uses
// the same distance samples, including the transition to the sloping shore.
import {CatmullRomCurve3,Vector3} from 'three'
import {westernAccess} from './urbanPlan.js'
import {F} from './urbanMaterial.js'
const ivory=[.85,.84,.76],quartz=[.53,.54,.524],steel=[.19,.23,.249],
  cyan=[.122,.345,.392],terracotta=[.61,.237,.117],red=[.82,.182,.068],
  slate=[.117,.165,.191],amber=[1,.71,.33],sand=[.75,.635,.467]
const sides=[-1,1]

function road(points,half,ground){
  const controls=points.map(p=>new Vector3(p[0]??p.x,0,p[1]??p.z))
  const curve=new CatmullRomCurve3(controls)
  curve.arcLengthDivisions=points.length*48
  const path=curve.getSpacedPoints(Math.ceil(curve.getLength()/6))
  const start=points[0],end=points.at(-1)
  for(let i=0;i<path.length;i++){
    const p=path[i],a=path[i-1]||p,b=path[i+1]||p
    p.yaw=Math.atan2(b.x-a.x,b.z-a.z)
    const c=Math.cos(p.yaw),s=Math.sin(p.yaw)
    p.y=0
    for(let k=-1;k<=1;k+=.5)p.y=Math.max(p.y,ground(p.x+k*c*half,p.z-k*s*half))
    // A short embankment and a long level main span over the inlet.
    p.y+=.64
    // The old coastal terrace now crosses the tidal inlet on a high deck.
    if(p.x>1020&&p.x<1250&&Math.abs(p.z+2450)<160)p.y=Math.max(p.y,44)
    if(p.x<700&&p.z>-2740&&p.z< -1980)p.y=Math.max(p.y,33)
  }
  for(let j=0;j<2;j++){
    path.reverse()
    for(let i=1;i<path.length;i++)path[i].y=Math.max(path[i].y,path[i-1].y-.52)
  }
  for(let n=0;n<4;n++){
    let y=path[0].y
    for(let i=1;i<path.length-1;i++){
      const p=path[i],temp=p.y
      p.y=Math.max(temp,(y+2*temp+path[i+1].y)*.25)
      y=temp
    }
  }
  for(const [j,node] of [[0,start],[path.length-1,end]]){
    if(node.y===undefined)continue
    const delta=node.y+.025-path[j].y
    for(let i=0;i<10;i++)path[j+(j?-i:i)].y+=delta*(1-i/10)
  }
  return path
}
export function esplanade(buffers,segments,blocks,trees,ground,random,stats){
  const {add:b,fine:s,beam,ribbon}=buffers
  const rng=random(492312)
  const promenade=road([westernAccess(-4190),[1592,-4290],[1290,-4231],[1103,-4050],
    [995,-3772],[812,-3520],[827,-3260],[756,-3020],[762,-2862],[642,-2686],
    [632,-2560],[632,-2360],[632,-2150],[650,-2050],[785,-1942],[956,-1905],
    [1108,-1741],[1357,-1669],[1515,-1760],westernAccess(-1840)],10,ground)
  function closest(path,x,z){
    let best=Infinity,found
    for(const p of path){
      const d=(p.x-x)**2+(p.z-z)**2
      if(d<best){found=p;best=d}
    }
    return found
  }
  const mid=closest(promenade,756,-3020)
  const cross=road([mid,[896,-3056],[1084,-2898],[1200,-2850],[1312,-2901],westernAccess(-2960)],7.4,ground)
  const n=closest(promenade,1103,-4050),u=closest(cross,1084,-2898),v=closest(promenade,1108,-1741)
  const ridge=road([n,[1225,-3854],[1210,-3640],[1095,-3450],[996,-3300],u],6.3,ground)
  const gardens=road([u,[1036,-2715],[1146,-2470],[1203,-2278],[1096,-2103],[1037,-1900],v],6.3,ground)
  const roads=[promenade,cross,ridge,gardens],junctions=[mid,n,u,v]
  let metres=0,buildings=0
  const foot=[]
  function parcel(p,side,idx){
    const yaw=p.yaw-side*Math.PI*.5
    const w=13+rng()*11,d=12+rng()*8
    const off=24+rng()*6
    const x=p.x+side*Math.cos(p.yaw)*off,z=p.z-side*Math.sin(p.yaw)*off
    if(Math.abs(z+2460)<142&&x>1010||x<843||x>1340||z< -4110||z> -1707)return
    const near=(x,z,a,b,r)=>((x-a)**2+(z-b)**2)<r*r
    if(foot.some(q=>near(x,z,q.x,q.z,28)))return
    for(const path of roads)if(path.some(q=>near(x,z,q.x,q.z,22)))return
    let h=ground(x,z)
    for(const k of sides)for(const j of sides)h=Math.max(h,ground(x+k*13,z+j*13))
    if(Math.abs(h-p.y)>6||h<25)return
    foot.push({x,z})
    buildings++
    const base=h+.56,stories=2+Math.floor(rng()**2*5),height=stories*3.5
    const sin=Math.sin(yaw),cos=Math.cos(yaw)
    const facade=[sand,ivory,quartz,terracotta][idx%4]
    const roof=idx%3?slate:terracotta
    function local(fn,i,j,k,W,H,D,color,mode=0,rot=0){
      fn(x+i*cos+k*sin,base+j,z-i*sin+k*cos,W,H,D,color,mode,'box',yaw,0,rot)
    }
    local(b,0,-4,0,w+3.4,8,d+3.4,quartz,F.paver)
    local(b,0,height*.5,0,w,height,d,facade,idx%3?F.brick:F.ribbon)
    if(stories<=3&&idx%3){
      for(const k of sides)local(b,0,height+d*.089,k*d*.25,w+1.38,.55,d*.57,roof,F.shingle,k*.349)
    }else{
      local(b,0,height+.25,0,w+1.4,.54,d+1,roof,F.slate)
      local(s,-w*.21,height+1.36,0,w*.34,1.8,d*.44,quartz,F.vent)
      local(s,w*.21,height+.72,0,w*.32,.41,d*.62,cyan,F.solar)
    }
    local(b,0,1.56,d*.5+.12,w*.88,3,.26,steel,F.shop)
    for(let j=1;j<stories;j++){
      local(b,0,j*3.5,d*.5+.62,w*.85,.24,1.8,ivory)
      local(s,0,j*3.5+.57,d*.5+1.5,w*.85,.93,.088,cyan,F.glass)
      local(s,0,j*3.5+1.06,d*.5+1.5,w*.85,.088,.11,steel)
    }
    blocks.push([x,z,w*.5,d*.5,base+height+2,0,cos,sin])
    for(const t of sides){
      const a=x+t*(w*.5+1.74)*cos+sin*6,c=z-t*(w*.5+1.74)*sin+cos*6
      trees.push(a,ground(a,c),c,6+rng()*8)
    }
  }
  for(const [k,path] of roads.entries()){
    const width=[19.2,13.4,11.6,11.6][k]
    metres+=ribbon(path,width,0,k?25:24)
    for(let i=1;i<path.length;i++){
      const a=path[i-1],p=path[i],x=(a.x+p.x)*.5,z=(a.z+p.z)*.5,y=(a.y+p.y)*.5
      const yaw=Math.atan2(p.x-a.x,p.z-a.z),length=p.distanceTo(a)
      const h=ground(x,z),span=x<700&&z>-2740&&z< -1990
      const deck=y-h>6
      const opening=junctions.some(q=>(x-q.x)**2+(z-q.z)**2<14**2)
      const dy=deck?1.86:Math.max(2.3,y-h+3)
      segments.push([a.x,a.z,p.x,p.z,k?1:2])
      b(x,y-dy*.5-.271,z,width+.6,dy,length+.13,deck?steel:quartz,0,'box',yaw,0,-Math.asin((p.y-a.y)/length))
      if(deck)blocks.push([x,z,width*.5,length*.5,y,y-dy,Math.cos(yaw),Math.sin(yaw)])
      if(deck&&i%7===1&&!span){
        b(x,(y+h)*.5-1.3,z,4.3,y-h,4.3,quartz,0,'drum')
        b(x,y-3.3,z,width-.8,2.8,4.7,ivory,0,'box',yaw)
      }
      if(opening||i<3||i>path.length-3)continue
      for(const side of sides){
        const off=(width*.5-.26)*side
        const X=x+Math.cos(yaw)*off,Z=z-Math.sin(yaw)*off
        b(X,y+.26,Z,.6,.6,length+.14,ivory,0,'box',yaw,0,-Math.asin((p.y-a.y)/length))
        if(deck)s(X,y+1.05,Z,.12,.52,length+.08,steel,0,'box',yaw)
        if(i%8===1){
          s(X,y+4.16,Z,.22,8.38,.22,steel)
          s(X,y+8.38,Z,.84,.39,1.19,amber,F.lamp,'box',yaw)
        }
        if(i%6===3&&!span)parcel(p,side,i+k*11+(side+1)/2)
      }
    }
  }
  // The asymmetrical shoreline leaves room for a long paired cable span.
  for(const [z,dir] of [[-2532,-1],[-2200,1]]){
    const {x,y}=closest(promenade,632,z)
    for(const side of sides){
      const u=x+side*11.4
      b(u,(y-6)*.5,z,8.6,y+6,10.2,quartz,0,'drum')
      b(u,1.2,z,11.3,5.2,14.2,steel,0,'drum')
      b(u,y+41,z,4.2,88,6.8,ivory,0,'taper')
      b(u,y+84,z,3.56,4.6,4.5,red)
      b(u,y+87,z,1.33,1.27,1.33,red,F.lamp)
      blocks.push([u,z,3.2,4.2,y+88,0])
      for(const sign of sides)for(let j=0;j<13;j++){
        const target=closest(promenade,632,z+sign*(26+10.5*j))
        beam(u,y+52+j*2.34,z,target.x+side*9.52,target.y-.1,target.z,.293,ivory)
      }
    }
    for(const h of [17,46,79])b(x,y+h,z,23.26,2.3,4.5,ivory)
    for(const j of [1,2]){
      const p=closest(promenade,632,z+dir*(175+44*j))
      b(p.x,p.y*.5-1,p.z,6.9,p.y,7,quartz,0,'drum')
    }
  }
  // Native tree crowns fill the spaces left between walks and terraces.
  const all=roads.flat()
  for(let i=0;i<3800;i++){
    const x=600+rng()*853,z=-4490+rng()*3060
    const y=ground(x,z)
    if(y<11||y>55||((x-2530)/1600)**2+((z+3000)/2420)**2<.79**2)continue
    if(all.some(p=>(p.x-x)**2+(p.z-z)**2<16**2)||foot.some(p=>(p.x-x)**2+(p.z-z)**2<18**2))continue
    trees.push(x,y,z,6+rng()*16)
  }
  stats.bayRoadM=Math.round(metres)
  stats.terraces=buildings
  return promenade
}

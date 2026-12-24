import {surveyPoint} from './urbanPlan.js'
import {F} from './urbanMaterial.js'
import {roadX,roadZ} from './urbanTraffic.js'
import {metal,steel,stone,pearl,ink,gold,aqua,wood,red,oxide} from './urbanSkyline.js'

const asphalt=[.16,.176,.178],kerb=[.655,.668,.64],amber=[.98,.697,.238]
const sides=[-1,1]

// One pavement ribbon per physical link and one square per junction. The
// outside streets have full width even when there is only a lot on one side.
export function roads({add:b,fine:s},lots){
  const links=new Map(),nodes=new Map(),parkable=new Set()
  function node(i,j){
    const key=i*32+j
    if(!nodes.has(key))nodes.set(key,{i,j,degree:0})
    return nodes.get(key)
  }
  function link(i,j,east){
    const key=(i*32+j)*2+Number(east)
    let e=links.get(key)
    if(!e){
      node(i,j).degree++
      node(i+Number(east),j+Number(!east)).degree++
      e={i,j,east,users:0}
      links.set(key,e)
    }
    e.users++
    return key
  }
  for(const lot of lots){
    const {i,j}=lot
    lot.street=[link(i,j,false),link(i,j,true),link(i+1,j,false),link(i,j+1,true)]
  }
  const height=22
  let signals=0,lamps=0,shelters=0,bends=0,slanted=0,length=0
  const roadSegments=[],boundary=[]
  for(const [id,{i,j,east,users}] of links){
    const x=roadX(i)+(east?72:0),z=roadZ(j)+(east?0:70)
    const level=east&&(j===15||j===16)?2:(east?j:i)%4===0?1:0
    let prev=surveyPoint(roadX(i),roadZ(j)),first,last
    for(let l=1;l<=16;l++){
      const p=surveyPoint(roadX(i)+(east?9*l:0),roadZ(j)+(east?0:8.75*l))
      const dx=p.x-prev.x,dz=p.z-prev.z
      length+=Math.hypot(dx,dz)
      last=Math.atan2(east?dz:dx,east?dx:dz)
      if(l===1)first=last
      if(Math.abs(last)>.175)slanted++
      if(users===1)boundary.push([prev.x,prev.z,p.x,p.z])
      roadSegments.push([prev.x,prev.z,p.x,p.z,level])
      prev=p
    }
    if(Math.abs(last-first)>.057)bends++
    const span=east?130:126
    const bridge=!east&&j===15&&i>=3&&i<=11
    // Local u follows the carriageway, v is the cross-section. On a
    // raised bridge the road markings continue over both approach ramps.
    function street(fn,u,y,v,w,h,d,c,mode=0,grade=0){
      if(east)fn(x+u,height+y,z+v,w,h,d,c,mode)
      else fn(x+v,height+y,z+u,d,h,w,c,mode,'box',0,0,grade)
    }
    if(!bridge){
      street(b,0,.121,0,span,.258,14,asphalt,F.road)
      if(users===2)parkable.add(id)
    }else{
      street(b,0,.641,0,52,.408,14,asphalt,F.road)
      for(const side of sides){
        street(b,side*51,.121,0,24,.258,14,asphalt,F.road)
        street(b,side*32.5,.4075,0,Math.hypot(13,.595),.28,14,asphalt,F.road,side*Math.atan(.595/13))
      }
    }
    for(const k of sides){
      if(!bridge)street(s,0,.574,k*7.169,span-.28,.34,.352,kerb)
      for(const u of [-50,0,50]){
        if(bridge&&u===0)continue
        const v=k*8.33,post=(a,h,d,w,r,c,mode)=>street(s,u,a,d,w,h,r,c,mode)
        post(1.12,1.43,v,.592,.592,metal)
        post(4.92,8.4,v,.257,.257,steel)
        post(9.16,.244,k*6.86,.322,3.21,steel)
        post(8.91,.33,k*5.59,.691,1.59,ink)
        post(8.68,.16,k*5.56,.604,1.46,[1,.847,.567],F.lamp)
        if(u===0)post(6.21,1.93,k*9.117,.215,1.48,(i+j)%2?oxide:aqua,F.banner)
        lamps++
      }
    }
    if(users===2&&east&&(i*7+j*3)%5===0&&j!==15&&j!==16){
      // Bus shelters face the kerb, with a bench and route board.
      const u=16,k=i%2?1:-1
      street(s,u,3.89,k*9.17,10.28,.318,3.2,aqua)
      street(s,u,3.65,k*7.89,9.86,.19,.22,amber,F.lamp)
      street(s,u,2.236,k*10.43,9.85,2.95,.229,steel,F.glass)
      street(s,u,1.239,k*9.722,7.1,.321,.83,wood)
      for(const a of sides){
        street(s,u+a*4.73,2.08,k*8.21,.263,3.16,.263,metal)
        street(s,u+a*3.19,.934,k*9.72,.327,.55,.638,metal)
      }
      street(s,u+6.7,2.2,k*8.148,.201,3.26,.201,metal)
      street(s,u+6.7,3.63,k*8.148,1.13,1.19,.28,aqua,F.banner)
      shelters++
    }
  }
  for(const {i,j,degree} of nodes.values()){
    const x=roadX(i),z=roadZ(j)
    b(x,height+.121,z,14,.258,14,asphalt,F.road)
    if(degree!==4)continue
    for(const east of [false,true])for(const k of sides){
      // Red, amber and green lenses are drawn by the controller in the
      // material. All roads in one direction share the same green wave.
      const u=k*8.32,v=(east?-k:k)*8.63
      function part(along,level,cross,w,h,d,c,mode=0){
        if(east)s(x+along,height+level,z+cross,w,h,d,c,mode)
        else s(x+cross,height+level,z+along,d,h,w,c,mode)
      }
      part(u,3.92,v,.253,6.78,.253,steel)
      part(u,7.31,v*.604,.272,.261,7.19,steel)
      part(u,6.128,v*.266,.64,2.28,.91,ink)
      part(u+k*.337,6.128,v*.266,.147,2.101,.786,ink,east?F.signalX:F.signalZ)
      part(u,4.19,v,.311,.647,2.71,(i+j)%2?aqua:metal,F.banner)
      signals++
    }
  }
  Object.defineProperty(roadSegments,'boundary',{value:boundary})
  const corners=Array.from(nodes.values()).filter(n=>n.degree===2).map(n=>surveyPoint(roadX(n.i),roadZ(n.j)))
  return {parkable,roadSegments,corners,stats:{links:links.size,junctions:nodes.size,signals,lamps,shelters,
    length:Math.round(length),bends,slanted,sections:roadSegments.length}}
}

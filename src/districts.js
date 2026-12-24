import {strand} from './strand.js'
import {strandRides} from './strandFair.js'
import {bayPlaces} from './bayPlaces.js'
import {viaduct} from './parkway.js'
import {stampCity} from './urbanGround.js'
import {waterworks} from './waterworks.js'
import {joineryRange} from './urbanDetail.js'
import {esplanade} from './esplanade.js'
import {plan,offset,district} from './urbanPlan.js'
import {footprint,survey,layout,cottage} from './urbanEdge.js'
import {buildRoads} from './urbanRoads.js'
import {traffic} from './urbanTraffic.js'
import {F,fabric} from './urbanMaterial.js'
import {skyline,styles,pearl,sand,stone,steel,metal,ink,gold,blue,aqua,pool,oxide,copper,green,wood,red} from './urbanSkyline.js'

const sides=[-1,1],tau=Math.PI*2
const asphalt=[.139,.162,.181],paved=[.421,.449,.445],tile=[.568,.538,.484]
const glass=[aqua,blue,[.17,.286,.337],[.18,.386,.45],[.214,.372,.414],[.257,.255,.214]]
const home=[pearl,sand,stone,[.74,.682,.57],[.627,.551,.476],[.752,.756,.733]]
const masonry=[[.593,.34,.223],[.553,.248,.172],[.695,.44,.304],sand,[.479,.347,.303]]
const cars=[pearl,stone,steel,blue,oxide,gold,pearl,red,ink,aqua]
const gardens=[[.207,.386,.149],[.126,.285,.137],[.205,.323,.153],green]
const pick=(r,items)=>items[Math.floor(r()*items.length)]

function publicWorks({add:b,fine:s,blocks,urban},parked){
  function parkCar(x,y,z,r,across,sign){
    const delivery=r()<.081
    const tint=delivery?(r()>.5?gold:aqua):pick(r,cars)
    const model=delivery?1:r()
    parked.push({x,y,z,tint,type:model>.894?2:[4,5,7,9,11,0,0][Math.floor(model*7)],yaw:across?sign*Math.PI*.5:sign<0?Math.PI:0})
  }
  function park(x,y,z,r){
    const type=r()
    b(x,y+.081,z,112,.16,109,pick(r,gardens),F.lawn)
    for(const k of sides){
      b(x,y+.212,z,4.8,.126,151,sand,0,'box',k*.797)
      for(let j=-3;j<=3;j++){
        b(x+j*15,y+.61,z+k*52,9,.89,2.17,[.117,.283,.096])
        s(x+k*52,y+.733,z+14.5*j,2.67,1.19,7.38,[.106,.234,.134])
      }
    }
    for(let j=0;j<86;j++){
      const u=r()*100-50,v=r()*97-48
      if(Math.hypot(u,v)>31&&Math.abs(Math.abs(u)-Math.abs(v))>6)
        urban.push(x+u,y+.11,z+v,10+r()*15)
    }
    b(x,y+.355,z,61,.27,61,sand,F.paver,'drum')
    // Seating is laid out on the stone promenade between the diagonals.
    // Keep tree positions and the central plaza clear.
    for(let i=0;i<8;i++){
      const a=(i+.5)*tau/8,u=Math.sin(a),v=Math.cos(a)
      const at=(offset,up,rad,w,h,d,c)=>{
        s(x+u*rad+v*offset,y+up,z+v*rad-u*offset,w,h,d,c,0,'box',a)
      }
      if(i%3===0&&type>.46){
        const xx=x+u*26,zz=z+v*26
        s(xx,y+1.405,zz,2.46,.178,2.46,wood,0,'tank')
        s(xx,y+2.19,zz,.165,3.51,.165,metal)
        s(xx,y+4.13,zz,5.84,1.26,5.84,i%2?oxide:aqua,0,'cone')
        s(xx,y+3.49,zz,5.89,.172,5.89,sand,0,'drum')
        for(const k of sides)at(k*1.95,.87,26,.76,.764,1.86,wood)
      }else{
        for(const k of sides)at(k*1.461,.788,28,.261,.62,.975,steel)
        at(0,1.152,28,4.29,.193,1.076,wood)
        at(0,1.627,28.45,4.28,.74,.188,wood)
      }
    }
    if(type<.46){
      b(x,y+.816,z,51,1.06,51,stone,0,'drum')
      b(x,y+1.38,z,48,.26,48,pool,F.water,'drum')
      for(let j=0;j<16;j++){
        const a=tau*j/16,u=Math.sin(a),v=Math.cos(a)
        s(x+u*18,y+1.661,z+v*18,1.65,.34,1.65,stone,0,'tank')
        s(x+u*18,y+1.906,z+v*18,.753,.293,.753,[.479,.822,.895],F.lamp,'tank')
        for(let k=0;k<5;k++){
          const t=(k+.5)/5,du=1.953,dv=11.2*(1-2*t)/5
          const rad=18-9.763*t
          s(x+u*rad,y+1.969+11.2*t*(1-t)-.112,z+v*rad,.305,.304,Math.hypot(du,dv)+.055,[.493,.841,.903],F.water,'box',a,0,Math.atan2(dv,du))
        }
      }
      for(let j=0;j<3;j++){
        const yy=y+2+j*2.41
        b(x,yy,z,3.38,4.27,3.38,sand,0,'tank')
        b(x,yy+1.27,z,14-3*j,1.36,14-3*j,pearl,0,'flare')
      }
    }else if(type<.74){
      for(let j=0;j<3;j++){
        const a=j*tau/3
        b(x+Math.sin(a)*5,y+15,z+Math.cos(a)*5,32,32,32,j===0?gold:oxide,0,'rim',a,.14,Math.PI*.159)
      }
      blocks.push([x,z,17,17,y+32])
    }else{
      b(x,y+1.12,z,40,1.77,40,paved,0,'drum')
      for(let j=0;j<12;j++){
        const a=j*tau/12
        b(x+15*Math.sin(a),y+9,z+15*Math.cos(a),1.81,15,1.81,pearl,0,'tank')
      }
      b(x,y+17,z,36,2.19,36,sand,0,'drum')
      b(x,y+18,z,33,22,33,aqua,0,'dome')
      blocks.push([x,z,18,18,y+29])
    }
  }
  function industry(x,y,z,r){
    const trim=pick(r,[oxide,aqua,metal])
    b(x-18,y+7,z-12,72,14,78,stone,F.vent)
    blocks.push([x-18,z-12,36,39,y+20])
    for(let j=-2;j<=2;j++){
      const u=x-18+j*14.4
      b(u,y+16.36,z-12,15.26,1.12,79,pearl,F.shingle,'box',0,.328)
      b(u+6.88,y+16.16,z-12,.91,4.36,77,blue,F.glass)
      b(u,y+10,z+27.15,12,5.18,.61,trim,F.vent)
    }
    for(let j=-1;j<=1;j++){
      const v=z-10+27*j
      b(x+37,y+12,v,22,24,22,pearl,F.vent,'drum')
      b(x+37,y+18,v,22.26,2.72,22.26,trim,0,'drum')
      b(x+37,y+24,v,22,4.98,22,stone,0,'cone')
      b(x+37,y+26.65,v,4,.75,4,steel,0,'tank')
      blocks.push([x+37,v,11,11,y+27])
    }
    b(x-7,y+.112,z+43,84,.192,10,asphalt,F.parking)
    for(let j=-12;j<=12;j++)if(r()<.58)parkCar(x-7+j*3+1.5,y+.213,z+43,r,false,1)
    for(let j=0;j<2;j++){
      const u=x-45+j*18
      s(u,y+1.87,z+30,11.54,3.72,3.35,j?oxide:aqua,F.vent)
      s(u-7.2,y+1.6,z+30,3.07,3.2,3.23,pearl)
    }
  }
  return {park,industry}
}

export function buildCity(scene,lightSource,_material,blocks,ground,random){
  const urban=[],parked=[],roadSegments=[]
  const buffers=fabric(scene,lightSource)
  const network=plan(ground,random),stats={}
  const promenade=esplanade(buffers,roadSegments,blocks,urban,ground,random,stats)
  waterworks(buffers,blocks,ground,random,urban)
  const lots=[]
  const surveyor=survey(network,roadSegments,blocks)
  urban.excludesVegetation=surveyor.excludes
  Object.assign(stats,buildRoads(buffers,network,roadSegments,urban,ground,random,parked))
  const link=viaduct(buffers,network.routes,blocks,ground)
  const parts=layout(buffers,blocks,urban,parked),styleCounts=Array(styles.length).fill(0)
  const {site,close,add:b}=parts
  parts.styleCounts=styleCounts
  const towers=skyline(parts),civic=publicWorks(parts,parts.parked)
  const anchorCounts={},landmarks={},zones={}
  const civicSites=[
    ['gateway',2314,-2820,124,87],['beacon',2060,-3100,112,96],
    ['sail',1860,-3270,113,98],['observation',2750,-2840,87,88],
    ['spiral',2800,-3520,92,92],['wheel',1990,-2630,112,47],
    ['stadium',1850,-2110,138,118],['park',2450,-3050,125,124],
    ['park',2900,-4060,125,124],['park',3030,-1790,125,124],
    ['industry',2790,-4500,128,129],['industry',2340,-4370,128,129]
  ]
  for(const [id,u,v,w,d] of civicSites){
    // Sites have a minimum clear envelope. Move the less constrained
    // landmarks to the nearest open block, preserving the twin tower gap.
    for(let i=0;i<2300;i++){
      const ring=7*Math.sqrt(i),a=i*2.39996
      const x=u+ring*Math.cos(a),z=v+ring*Math.sin(a)
      if(ground(x,z)!==22)continue
      const yaw=i===0?0:.19*Math.sin(a)
      const lot=footprint(x,z,yaw,w,d)
      if(surveyor.busy(lot))continue
      surveyor.reserve(lot)
      lots.push(lot)
      site(x,z,yaw)
      b(x,22.28,z,w-1,.95,d-1,id==='park'?green:paved,F.paver)
      if(towers[id])towers[id](x,22.755,z)
      else civic[id](x,22.755,z,random(1005+i))
      close()
      anchorCounts[id]=(anchorCounts[id]||0)+1
      landmarks[id]=[Math.round(x),Math.round(z)]
      break
    }
  }
  const venues=bayPlaces(parts,surveyor,lots,ground,random)
  const paint=[[.71,.274,.138],[.363,.191,.138],[.284,.217,.193],[.139,.258,.262],[.326,.351,.319]]
  let dwellings=0,total=0
  const index=new Map()
  for(const [i,road] of network.routes.entries())index.set(road,i)
  const roads=network.routes.slice().sort((a,b)=>b.rank-a.rank)
  for(const road of roads){
    const {path,rank,width}=road
    if(road.bridge||road.dedicated||road.strand)continue
    for(const side of sides){
      const r=random(471759+index.get(road)*6961+side*15821)
      const theme=Math.floor(r()*paint.length)
      const walk=[1.97,3.14,4.6][rank]
      let next=7+r()*10
      for(let i=1;i<path.length-1;i++){
        const p=path[i]
        if(p.d<next||p.open)continue
        const zone=district(p.x,p.z)
        const centre=zone==='centre',secondary=zone==='station',mixed=zone==='mixed'
        const town=zone==='town',hills=zone==='hills',outer=zone==='suburb'
        const dense=centre||secondary||mixed
        const zoneStats=zones[zone]??={buildings:0,metres:0,sumHeight:0}
        const gap=town?.18:hills?.21:outer?.14:dense?.016:.12
        next=p.d+7
        if(r()<gap){next+=4+16*r();continue}
        const house=town||hills||outer&&r()<.78||mixed&&r()<.167
        const w=house?10+r()*7:centre?32+r()*27:27+r()*23
        const d=house?9+r()*9:dense?26+r()*19:21+r()*13
        const setback=house?3+r()*6:4+r()*3
        const yaw=p.yaw-side*Math.PI*.5
        const base=width*.5+walk+d*.5+setback
        const {x,z}=offset(p,side*base)
        if(x<1380&&z< -1600||x>3830)continue
        const lot=footprint(x,z,yaw,w+(house?3.3:4.6),d+(house?4.4:6))
        if(surveyor.busy(lot))continue
        let low=Infinity,high=-Infinity
        for(const a of sides)for(const t of sides){
          const h=ground(x+a*lot.a*lot.c+t*lot.b*lot.s,z-a*lot.a*lot.s+t*lot.b*lot.c)
          low=Math.min(low,h);high=Math.max(high,h)
        }
        if(low<5||high-low>(house?8:3.6)||Math.abs(p.y-high)>6)continue
        surveyor.reserve(lot)
        lot.home=house;lots.push(lot)
        const y=Math.max(high+.76,p.y+.18)
        next=p.d+w+(house?3.9:4.8)+r()*(dense?2:8)
        const core=Math.exp(-((x-2150)**2+(z+3090)**2)/285000)
        const east=Math.exp(-((x-2960)**2+(z+3640)**2)/197000)
        const power=Math.max(core,east*.64)
        const height=house?5.9+3.2*Math.floor(r()*(town?2.2:3)):
          16+Math.round(r()*(outer?4:8)+power*(11+34*r()))*3.68
        site(x,z,yaw)
        const pavedDepth=d+(house?3.9:5.75)
        const stem=y-low+1.1
        b(x,y-stem*.5,z,w+(house?2.4:4.1),stem,pavedDepth,house?pick(r,gardens):paved,house?F.lawn:F.paver)
        if(house){
          cottage(parts,x,y,z,w,d,height,r,{roof:paint[(theme+(r()<.74?0:1))%paint.length],wall:pick(r,home)})
          dwellings++
        }else{
          const family=height>74?[0,1,3,4,5,6,7,11,0,11]:[2,1,8,10,9,2,3,1,6,0]
          const style=pick(r,family)
          towers.building(x,y,z,w,d,height,style,pick(r,style===2?masonry:style===1||style===3?home:glass),r)
          if(style<4){
            for(const k of sides){
              parts.fitting(x+k*w*.23,y+3.96,z+d*.5+.09,w*.195,1.39,.36,metal,0,'grille')
              parts.closeup(x+k*w*.27,y+height+.88,z-d*.424,w*.397,1.06,.178,steel,0,'baluster')
            }
          }
        }
        close()
        zoneStats.buildings++;zoneStats.sumHeight+=height
        total++
      }
    }
  }
  venues.innerCourts(roads)
  for(const {path} of roads.filter(r=>!r.dedicated&&!r.strand))for(let i=1;i<path.length;i++){
    const p=path[i],zone=zones[district(p.x,p.z)]
    if(zone)zone.metres+=p.d-path[i-1].d
  }
  for(const values of Object.values(zones)){
    values.metres=Math.round(values.metres)
    values.meanHeight=Math.round(values.sumHeight/values.buildings*10)/10
    values.buildingsPerKm=Math.round(1000*values.buildings/values.metres)
    delete values.sumHeight
  }
  const terraces=strand(parts,surveyor,lots,ground,roads,random)
  stampCity(lightSource,network,lots)
  const {city,roofTiles}=buffers.finish()
  Object.defineProperty(roadSegments,'express',{value:network.express})
  const rides=strandRides(city,lightSource)
  city.userData.strand=terraces
  city.userData.link=link;city.userData.venues={places:venues.places,counts:venues.counts}
  city.userData.roadSegments=roadSegments
  city.userData.promenade=promenade
  city.userData.architecture={styles,styleCounts,anchorCounts,landmarks,zones,dwellings,
    plots:total,minYaw:Math.min(...parts.poses.map(p=>p.yaw)),maxYaw:Math.max(...parts.poses.map(p=>p.yaw))}
  city.userData.roads={...stats,trimmedPatches:city.userData.trimmedPaving}
  const moveTraffic=traffic(city,lightSource,network.routes,parked,random),updateFrames=joineryRange(roofTiles)
  function updateCity(eye,low){
    rides(eye)
    moveTraffic(eye,low)
    updateFrames(eye,low)
  }
  return {city,roofTiles,urban,updateCity}
}

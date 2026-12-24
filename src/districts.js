import {joineryRange} from './urbanDetail.js'
import {esplanade} from './esplanade.js'
import {layout} from './urbanPlan.js'
import {parkway} from './urbanPaving.js'
import {roads} from './urbanRoads.js'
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

// Coordinates here are lot indices. These anchor the skyline, leaving the
// lower southern waterfront open to the player arriving from the bay.
const anchors=new Map([
  ['4/13','beacon'],['6/13','gateway'],['3/11','sail'],['9/12','observation'],
  ['6/10','spiral'],['3/14','wheel'],['4/16','stadium']
])
function publicWorks({add:b,fine:s,blocks,urban},parked,parkable){
  function parkCar(x,y,z,r,across,sign,eligible=true){
    const delivery=r()<.081
    const tint=delivery?(r()>.5?gold:aqua):pick(r,cars)
    const model=delivery?1:r()
    if(eligible)parked.push({x,y,z,tint,type:model>.894?2:[4,5,7,9,11,0,0][Math.floor(model*7)],yaw:across?sign*Math.PI*.5:sign<0?Math.PI:0})
  }
  function streets(x,h,z,r,canal,street){
    if(!canal)b(x,h+.322,z,130,.685,126,pick(r,[paved,tile,paved,stone]),F.paver)
    for(const sign of sides){
      // Short outer return links stay clear. On internal streets leave
      // gaps between parked cars and keep all crosswalks unobstructed.
      const side=sign>0?2:0
      for(let l=-2;l<=2;l++){
        const a=r()
        if(a<.4)parkCar(x+sign*66.82,h+.25,z+l*21+r()*5,r,false,sign,parkable.has(street[side])&&a<.37)
        const c=r()
        if(c<.42)parkCar(x+l*21+r()*5,h+.25,z+sign*64.82,r,true,-sign,parkable.has(street[side+1])&&c<.385)
      }
      for(let l=-48;l<=48;l+=16){
        if((!canal||Math.abs(l)>26)&&r()<.79)urban.push(x+sign*59,h+.64,z+l,9+r()*8)
        if(r()<.72)urban.push(x+l,h+.64,z+sign*57,8+r()*9)
      }
    }
  }
  function canal(x,h,z,i,r){
    const bank=i===2||i===11?9:0
    const center=x+(i===2?bank*.5:i===11?-bank*.5:0)
    b(center,h+.382,z,144-bank,.242,44,pool,F.water)
    if(bank)b(x+(i===2?-60:60),h+.472,z,10,.59,44,sand,F.paver)
    for(const k of sides){
      b(x,h+.472,z+k*42.5,130,.57,41,paved,F.paver)
      b(x,h+.857,z+k*43.5,117,.341,23,pick(r,gardens),F.lawn)
      b(x,h+.8,z+k*22.4,130,.76,1.29,sand)
      for(let j=-4;j<=4;j++){
        urban.push(x+13.1*j,h+1,z+k*(42+r()*6),12+r()*9)
        s(x+12*j,h+1.21,z+k*28,3.7,.86,1.25,wood)
        s(x+12*j,h+1.76,z+k*28.5,3.7,.82,.17,wood)
      }
      if(i!==2){
        b(x-72+k*7.5,h+1.16,z,1.11,1.65,49,stone)
        for(let j=-2;j<=2;j++)s(x-72+k*7.5,h+2.48,z+j*9,1.37,1.52,1.24,sand)
      }
    }
    // Foreshortened hull, cabin, mast and small timber landing.
    if(r()>.21){
      const u=x+Math.round(r()*64-32),k=r()<.5?-1:1
      b(u,h+1.01,z+15*k,3.8,.84,15,wood)
      b(u-5.5,h+1.05,z+10*k,5.4,1.46,15,pearl,0,'flare')
      b(u-5.5,h+2.41,z+10.73*k,3.44,1.37,7.71,blue,F.glass)
      b(u-5.5,h+3.19,z+10.73*k,4.01,.34,8.11,pearl)
      b(u-5.5,h+5.03,z+10.73*k,.245,4.29,.245,metal)
    }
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
  return {streets,canal,park,industry}
}

export function buildCity(scene,lightSource,_material,blocks,ground,random){
  const urban=[]
  const lots=[],parked=[]
  const buffers=fabric(scene,lightSource)
  const parts=layout(buffers,blocks,urban,parked)
  const {site,close}=parts
  const b=parts.add
  for(let i=0;i<16;i++)for(let j=0;j<25;j++){
    const x=1450+144*i,z=-4640+140*j
    if(Math.hypot((x-2530)/1600,(z+3000)/2420)>.738)continue
    lots.push({i,j,x,z})
  }
  const {parkable,stats,roadSegments,corners}=roads(parts,lots)
  Object.assign(stats,parkway(buffers,roadSegments,corners,blocks,urban,random))
  const promenade=esplanade(buffers,roadSegments,blocks,urban,ground,random,stats)
  const styleCounts=Array(styles.length).fill(0)
  const anchorCounts={}
  parts.styleCounts=styleCounts
  const towers=skyline(parts),civic=publicWorks(parts,parts.parking,parkable)
  for(const {i,j,x,z,street} of lots){
    close()
    // Independent streams keep a change to a single lot from reshuffling
    // every other neighbourhood or changing the street trees.
    const index=1+i*25+j,r=random((index*2654435761)>>>0)
    const h=ground(x,z),y=h+.664,canal=j===15&&i>=2&&i<=11
    civic.streets(x,h,z,random((index*155111263)>>>0),canal,street)
    if(canal){civic.canal(x,h,z,i,r);continue}
    const anchor=anchors.get(i+'/'+j)
    if(anchor){
      site(x,z,118,116)
      towers[anchor](x,y,z);anchorCounts[anchor]=1
      continue
    }
    if(r()<.088||(j===14&&i===4)||(i===8&&j===12)){
      site(x,z,116,115);civic.park(x,y,z,r);continue
    }
    if((i>=13&&j<14||j<=2)&&r()<.74){
      site(x,z,119,116);civic.industry(x,y,z,r);continue
    }
    const core=Math.exp(-((x-2226)**2+(z+3010)**2)/386000)
    const east=Math.exp(-((x-3080)**2+(z+3480)**2)/226000)
    const density=Math.max(core,.79*east)
    const district=r()
    if((j>=19||i<3||i>=13)&&district<.659){
      // Terraced neighbourhoods with shared interior courtyards, slate
      // and terracotta pitched roofs and individual shop fronts.
      const n=r()>.34?3:2
      for(const k of sides){
        const rise=14+Math.floor(r()*4)*3.51
        for(let l=0;l<n;l++){
          const xx=x+(l-(n-1)*.5)*106/n
          const w=106/n-3-r()*5,d=26+r()*11
          site(xx,z+k*33,w+2,d+7)
          towers.building(xx,y,z+k*33,w,d,rise+r()*3.1,(index+l)%5===0?8:(index+l)%7===0?9:2,pick(r,masonry),r)
          close()
        }
      }
      b(x,y+.093,z,105,.176,18,pick(r,gardens),F.lawn)
      for(let k=-4;k<=4;k++)parts.urban.push(x+k*11,y+.16,z+r()*5,10+r()*8)
      continue
    }
    let plots
    if(district<.19){
      plots=[[-27,-11,43,73],[27,16,41,70]]
      b(x+27,y+.082,z-37,44,.163,23,green,F.lawn)
      b(x-27,y+.078,z+41,47,.151,16,green,F.lawn)
    }else if(district<.42){
      plots=[[-29,-29,42,39],[29,-29,41,42],[-29,29,39,41],[29,29,42,39]]
    }else if(district<.78){
      const dir=r()>.5?1:-1
      plots=[[-dir*28,0,45,76],[dir*29,-28,39,39],[dir*29,28,43,41]]
    }else{
      plots=[[0,-29,83,41],[-29,27,43,42],[27,27,39,41]]
    }
    plots.forEach(([u,v,w,d],lot)=>{
      const height=18+Math.round(10*r()+density*(13+35*r())*(lot===0?1:.71))*3.85
      const family=r()
      let style=height>66?(family<.34?0:family<.46?1:family<.66?3:family<.81?4:5):
        (family<.41?1:family<.68?2:family<.81?3:family<.92?0:5)
      const theme=(index*29+lot*13)%31
      if(theme<13){
        const quarter=height>60?[6,7,11,10,6,11,7]:[8,9,10,6,8,7,9]
        style=quarter[(index+lot)%quarter.length]
      }
      const cladding=style===2?masonry:style===1||style===3?home:glass
      const width=w+r()*6-5,depth=d+r()*5-4
      site(x+u,z+v,width+3,depth+8)
      towers.building(x+u,y,z+v,width,depth,height,style,pick(r,cladding),r)
      close()
    })
  }
  close()
  const {city,roofTiles}=buffers.finish()
  city.userData.roadSegments=roadSegments
  city.userData.promenade=promenade
  city.userData.architecture={styles,styleCounts,anchorCounts,plots:parts.poses.length,
    minYaw:Math.min(...parts.poses.map(p=>p.yaw)),maxYaw:Math.max(...parts.poses.map(p=>p.yaw))}
  city.userData.roads=stats
  const moveTraffic=traffic(city,lightSource,lots,parked,random),updateFrames=joineryRange(roofTiles)
  function updateCity(eye,low){
    moveTraffic(eye,low)
    updateFrames(eye,low)
  }
  return {city,roofTiles,urban,updateCity}
}

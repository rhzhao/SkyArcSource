import {surfClub} from './surfClub.js'
import {seaPier} from './seaPier.js'
import {curve} from './urbanPlan.js'
import {footprint} from './urbanEdge.js'
import {F} from './urbanMaterial.js'
import {pearl,ink,gold,metal,oxide,wood,aqua,sand,green,steel} from './urbanSkyline.js'

const tau=Math.PI*2
const ivory=[.925,.849,.651],hibiscus=[.877,.159,.092],lime=[.29,.51,.125]
const shades=[ivory,aqua,hibiscus,gold,[.194,.445,.652]]
// The timber spine follows the last dune ridge, with steps to the beach.
// Plant groups are kept off private parcels, pavements and the waterline.
export function beachfront(parts,record,ground,survey,random){
  const {add:b,fine:s,closeup:close,beam,urban,blocks}=parts
  const r=random(39563)
  const counts=record.beach={palms:0,umbrellas:0,cabins:0,promenade:0,groves:0}
  const path=curve([[1216,122],[1257,190],[1307,246],[1365,273],[1424,273],[1494,278],[1570,241],
    [1678,222],[1776,190],[1891,152],[1980,167],[2057,164],[2114,109]],4.55)
  function palm(x,z,y,scale){
    const dx=scale*(r()-.5)*.26,dz=scale*(r()-.5)*.18
    const u=x+dx,v=z+dz
    beam(x,y-.81,z,u,y+scale,v,.435,wood)
    for(let i=0;i<12;i++){
      const a=i*2.39996+r()*.23
      b(u,y+scale,v,1.1+r()*.79,1.2+r()*.64,scale*(.329+.107*r()),i%3?green:lime,0,'frond',a,0,(i%4-2)*.23)
    }
    for(let j=1;j<10;j++)s(x+dx*j*.1,y+scale*j*.1,z+dz*j*.1,.626,.14,.628,sand,0,'tank')
    counts.palms++
  }
  const bounded=(x,z,r)=>survey.busy(footprint(x,z,0,2*r,2*r))
  parts.site(0,0,0)
  for(let i=0;i<path.length;i++){
    const p=path[i],x=p.x,z=p.z
    const height=Math.max(ground(x,z),ground(x+3,z),ground(x-3,z),ground(x,z+3),ground(x,z-3))+.63
    p.y=height
  }
  for(let k=0;k<2;k++){
    path.reverse()
    for(let i=1;i<path.length;i++)path[i].y=Math.max(path[i].y,path[i-1].y-.48)
  }
  for(let i=1;i<path.length;i++){
    const p=path[i],a=path[i-1],x=p.x,z=p.z
    const dx=x-a.x,dz=z-a.z,len=Math.hypot(dx,dz)
    counts.promenade+=len
    const yaw=Math.atan2(dx,dz),tilt=-Math.atan2(p.y-a.y,len)
    const u=dz/len,v=-dx/len
    b(x-dx*.5,(p.y+a.y)*.5,z-dz*.5,7.62,.51,Math.hypot(len,p.y-a.y)+.24,wood,F.shingle,'box',yaw,0,tilt)
    if(i%2===1)for(const k of [-3.42,3.42]){
      const X=x+k*u,Z=z+k*v,foot=ground(X,Z)
      b(X,(p.y+foot)*.5-.5,Z,.57,p.y-foot+1.26,.57,wood,0,'tank')
      if(i%4===1){
        s(X,p.y+1.91,Z,.149,3.3,.15,metal)
        s(X,p.y+3.72,Z,.61,.97,.62,ivory,F.lamp,'tank')
      }
      s(X,p.y+.79,Z,.18,1.32,.18,ivory)
    }
    for(const k of [-3.42,3.42])if(i%14>2){
      s(x-dx*.5+k*u,(p.y+a.y)*.5+1.38,z-dz*.5+k*v,.15,.19,len+.32,ivory,0,'box',yaw,0,tilt)
    }
    if(i%3===0){
      const X=x+u*6,Z=z+v*6,Y=ground(X,Z)
      if(!bounded(X,Z,1.2)&&Y>2)palm(X,Z,Y,8.3+r()*6.87)
    }
    if(i%5===1){
      const X=x-u*9,Z=z-v*9,Y=ground(X,Z)
      if(Y<7||bounded(X,Z,3.4))continue
      if(Math.abs(X-1508)<14)continue
      const color=shades[(i%7)%5]
      b(X,Y+.66,Z,6.31,1.58,5.2,wood,0,'box',yaw)
      b(X,Y+2.98,Z,5.44,3.23,4.9,color,F.ribbon,'box',yaw)
      b(X,Y+4.78,Z,6.23,.57,5.66,ivory,F.shingle,'box',yaw,0,.073)
      b(X,Y+5.31,Z,4.1,.33,3.37,aqua,F.solar,'box',yaw,0,.073)
      blocks.push([X,Z,3.17,2.85,Y+5.53,Y-.52,Math.cos(yaw),Math.sin(yaw)])
      counts.cabins++
    }
  }
  for(let j=0;j<1160;j++){
    const x=1100+1080*r(),z=r()*364-79
    const y=ground(x,z)
    if(x>1766&&x<1958&&z>192&&z<241)continue
    if(y<8||bounded(x,z,3.57)||path.some(p=>(p.x-x)**2+(p.z-z)**2<115))continue
    const radius=1.61+r()*2.25
    if(r()<.47)urban.push(x,y,z,6.16+r()*10.96)
    else if(j%5===0)palm(x,z,y,8.4+6*r())
    for(let n=0;n<4;n++){
      const a=j+n*2.4,X=x+.75*radius*Math.sin(a),Z=z+.75*radius*Math.cos(a)
      s(X,ground(X,Z)-.39,Z,radius,2.52+r()*2,radius*1.31,n===1?lime:green,0,'dome',a)
    }
    counts.groves++
  }
  // Colour families alternate by concession, not by individual sunbed.
  for(let x=1178,i=0;x<2145;x+=11.6,i++){
    let z=433
    while(z>177&&ground(x,z)<2.5)z-=1.2
    if(z<=177||i%15>=12)continue
    for(let row=0;row<2;row++){
      const X=x+3*r(),Z=z-11*row-r()*2,y=ground(X,Z)
      if(X>1736&&X<1974&&(Z<239||Z>272||Math.abs(X-1863)<16))continue
      if(Math.abs(X-1508)<13||y<1.52||y>8.52||bounded(X,Z,3))continue
      const col=shades[Math.floor(i/13)%5]
      const hue=(i+row)%3?col:ivory
      const a=.29*Math.sin(x*.02)+.1*r()
      b(X,y+3.11,Z,5.36,1.64,5.36,hue,0,'cone')
      s(X,y+2.32,Z,5.45,.16,5.45,ivory,0,'drum')
      s(X,y+1.48,Z,.12,3.78,.13,wood)
      for(const k of [-1,1]){
        const u=X+k*1.07,v=Z+1.52,Y=ground(u,v)
        s(u,Y+.49,v,1.26,.32,2.4,ivory,0,'box',a)
        s(u,Y+.68,v,1.14,.11,2.22,hue,0,'box',a)
        s(u,Y+1.02,v-.69,1.14,.114,1.09,hue,0,'box',a,0,.82)
        close(u,Y+.29,v,1.03,.52,1.77,wood)
      }
      counts.umbrellas++
    }
  }
  // Light beacon on the outer spit, with open gallery and alternating bands.
  const x=1188,z=340,y=ground(x,z)
  b(x,y+1,z,19,3,19,stoneLight,0,'drum')
  for(let i=0;i<6;i++){
    b(x,y+4.48+i*4,z,10-i*.67,4.03,10-i*.67,i%2?oxide:pearl,0,'drum')
    s(x,y+4.48+i*4,z+(10-i*.67)*.5,1.32,2,.15,ink)
  }
  b(x,y+27,z,10,1.21,10,ink,0,'drum')
  b(x,y+29.32,z,6.36,3.51,6.36,gold,F.lamp,'drum')
  for(let i=0;i<16;i++){
    const a=i*tau/16
    s(x+4.56*Math.sin(a),y+28.21,z+4.56*Math.cos(a),.12,1.62,.12,pearl)
    s(x+4.56*Math.sin(a+.196),y+28.94,z+4.56*Math.cos(a+.196),1.81,.13,.14,metal,0,'box',a+.196)
  }
  b(x,y+32.54,z,8.6,3.67,8.6,oxide,0,'cone')
  blocks.push([x,z,5.34,5.34,y+34.4,0])
  parts.close()
  surfClub(parts,ground,record)
  seaPier(parts,ground,record,path)
}
const stoneLight=[.692,.676,.566]


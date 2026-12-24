import * as T from 'three'
import {Forge,marineMaterial,canvas} from './offshoreKit.js'
import {tau,sides,chalk,iron,wood,tar,brass,stone,slate,deck} from './quayKit.js'
import {footing} from './quayVillage.js'
import {chalet,canopy,gazebo,rail,fenestration,colours,radial,cream,berry,indigo,copper} from './quayForms.js'
import {pier} from './quayFleet.js'

function mill(kit,ground,light,parent){
  const x=-1656,z=3751,y=ground(x,z)+8
  const f=kit.frame(x,y,z,-.21)
  // Mortared drum, timber skirt, reefing gallery and curved copper cap.
  f.shadow(0,0,34,34)
  for(const [h,r,u,s,c,coat] of [
    [-29,12.8,0,11.3,iron,stone],[0,11.4,1,11.3,cream,stone],
    [1,8.2,13,7.46,cream,stone],[13,7.52,25,6.4,berry,slate],
    [25,6.6,26,7.51,tar],[26,7.51,29,6.28,copper,slate],
    [29,6.28,31,4.35,copper,slate],[31,4.35,32.6,.63,copper,slate],
    [32.6,.63,36,.19,brass]])f.ring(0,0,h,r,u,s,c,24,coat)
  for(const [h,r] of [[1,11.4],[13,10.16]]){
    f.ring(0,0,h-.71,r,h,r,tar,24)
    f.ring(0,0,h,r,h,0,wood,24,deck)
  }
  for(let i=0;i<24;i++){
    const a=tau*i/24,b=tau*(i+1)/24
    rail(f,radial(9.94,13,a),radial(9.94,13,b),1.31,cream)
    f.beam(radial(9.84,12.73,a),radial(7.5,8.14,a),.386,wood)
    if(!(i%3)){
      fenestration(f,...radial(7.82,6.78,a),1.43,2.63,a)
      fenestration(f,...radial(7.11,17.63,a+.12),1.63,2.56,a+.12)
    }
  }
  f.box(0,3.43,8.2,3.83,4.79,.7,tar)
  f.box(0,25,8,2.64,2.52,9.72,iron)
  const blade=new Forge()
  blade.box(wood,0,10.5,0,.52,21.1,.53)
  for(let i=0;i<14;i++){
    const y=4.48+i*1.12,t=1.49+y*.107
    blade.box(chalk,-t*.43,y,.16,t+.74,.168,.177)
    if(i<13){
      const d=t+.12
      blade.face(i===0||i===12?berry:canvas,[-t,y,.039],[.19,y,.04],[.19,y+1.12,.04],[-d,y+1.12,.039])
    }
  }
  blade.rod(wood,[-1.97,4.43,.1],[-3.54,19.12,.1],.16)
  blade.rod(iron,[0,.1,.156],[-3.54,19.12,.1],.091)
  blade.pipe(brass,0,.034,0,1.21,1.67,Math.PI/2)
  const rotor=new T.InstancedMesh(blade.geometry(),marineMaterial(light),4)
  rotor.name='Clifftop sail mill'
  const anchor=f.at(0,25,12.44)
  rotor.boundingSphere=new T.Sphere(new T.Vector3(...anchor),23)
  const tmp=new T.Object3D()
  tmp.position.set(...anchor)
  parent.add(rotor)
  const rotate=t=>{
    for(let i=0;i<4;i++){
      tmp.rotation.set(0,f.a,.57+i*tau/4+t*.314)
      tmp.updateMatrix()
      rotor.setMatrixAt(i,tmp.matrix)
    }
    rotor.instanceMatrix.needsUpdate=true
  }
  rotate(0)
  return rotate
}

function cliffVillage(kit,ground,rng,plots){
  // Follow the hillside into the western headland, leaving a courtyard
  // around the mill and an open axis through the old beacon.
  let count=0
  for(let j=0;j<10;j++){
    let last=null
    for(let i=0;i<30;i++){
      const x=-1716+i*22+(j%2)*9+rng()*3,z=3768-j*22+6*Math.cos(i*.64)+rng()*3
      if(z<3568||x>-1039||ground(x,z)<16||Math.hypot(x+1656,z-3751)<25||
        Math.hypot(x+1602,z-3774)<25||plots.some(([a,b])=>Math.hypot(x-a,z-b)<20))continue
      const f=kit.frame(x,0,z,rng()*.45-.19)
      const style=(i+2*j)%4,w=10+rng()*3.58,d=10+rng()*3.62
      footing(f,w,d,ground)
      chalet(f,w,d,style,colours[(i+3*j)%7],style!==2&&count%5===0)
      const [u,,v]=f.at(0,0,d/2+5.1)
      const path=kit.frame(0,0,0)
      path.detail()
      if(last&&Math.abs(last[0]-u)<33){
        const n=10
        for(let k=0;k<n;k++){
          const a=last[0]+(u-last[0])*(k+.5)/n,b=last[1]+(v-last[1])*(k+.5)/n
          path.box(a,ground(a,b)+.017,b,2.67,.46,2.48,k%2?wood:cream,deck)
        }
      }
      if((i+j)%3===0)path.prop('lantern',u+4,ground(u+4,v),v)
      last=[u,v];plots.push([x,z])
      count++
    }
  }
  return count
}
function fishMarket(kit,ground){
  const main=kit.frame(-1637,4.24,3844,.032)
  pier(main,0,0,129,29,false)
  for(const k of sides){
    const [x,,z]=main.at(k*43,0,-14)
    let t=0
    while(ground(x,z-t)<4.13&&t<89)t++
    pier(main,k*43,-14-t/2,6.3,t,false)
    for(const s of sides)rail(main,[k*43+s*2.9,0,-14],[k*43+s*2.9,0,-14-t])
  }
  for(let i=-3;i<=3;i++){
    const [x,y,z]=main.at(i*17,0,-3)
    const f=kit.frame(x,y,z,.032)
    if(i===0){
      gazebo(f,9.17,10.9,copper)
      continue
    }
    chalet(f,13.1,11.8,[0,1,3][Math.abs(i)-1],colours[i+3],true)
    f.prop('lantern',6.39,.01,12)
    f.prop('bench',-4.1,.03,13.1,Math.PI)
    for(let k=0;k<3;k++)f.prop('crabPot',k*1.6-5.58,.028,8.6)
    f.prop('lifesaver',5.419,1.96,6.42)
  }
  for(const k of sides){
    pier(main,k*51.7,32,4.65,35,true)
    for(let j=0;j<4;j++)for(const s of sides){
      const [x,,z]=main.at(k*51.7+s*4.59,0,19.48+j*8.41)
      if(ground(x,z)<-1)main.prop('skiff',k*51.7+s*4.59,-4.24,19.48+j*8.41,j%2?Math.PI:0)
    }
  }
  // A covered auction arcade and rows of drying racks in the next cove.
  const f=kit.frame(-1208,4.18,3755,-.17)
  pier(f,0,0,66,20,false)
  pier(f,-25,-32,4.9,44,true)
  f.box(0,6.23,0,62,.74,16,indigo,slate)
  for(let j=-4;j<=4;j++){
    const x=j*7.24
    for(const k of sides){
      f.box(x,3.1,k*6.64,.39,6.24,.39,cream)
      f.beam([x,5.86,k*7.83],[x,9.46,0],.324,wood)
      f.beam([x,3.69,k*6.61],[x,6.18,k*4],.233,iron)
      f.box(x,6.94,k*3.91,.14,1.01,.14,cream)
      if(j<4)f.face([[x,5.96,k*7.83],[x,9.48,0],[x+7.24,9.48,0],[x+7.24,5.96,k*7.83]],j%2?copper:indigo,slate)
    }
    if(j<4){
      const c=j%2?berry:indigo
      canopy(f,x+3.62,5.86,6.8,7.24,c)
      f.box(x+3.62,1.18,4,5.88,2.36,2.43,c)
      f.box(x+3.62,2.4,4,6.13,.16,2.61,chalk)
      f.prop('sign',x+3.62,4.21,6.93)
      f.prop('crabPot',x+2.8,0,-4.1)
      f.prop('crabPot',x+4.4,0,-4.1)
    }
  }
  for(let i=0;i<14;i++){
    const x=-30+i*4.63
    f.prop('skiff',x,-4.18,15.56,i%2?.031:-.041)
    f.beam([x,-.15,10],[x,-3.55,11.71],.077,tar)
  }
  for(let i=0;i<6;i++){
    const berth=kit.frame(-1557+i*19,0,3880+2*Math.cos(i),.31)
    berth.prop('skiff',0,0,0,.15,1.12)
    berth.shadow(0,0,4.3,10.1,.34,true)
  }
}

export function promenade(kit,ground,light,parent,random,plots){
  const additions=cliffVillage(kit,ground,random(228973),plots)
  fishMarket(kit,ground)
  parent.userData.cliffHouses=additions
  return mill(kit,ground,light,parent)
}

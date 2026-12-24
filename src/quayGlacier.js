import * as T from 'three'
import {Forge,marineMaterial} from './offshoreKit.js'
import {tau,sides,chalk,ink,iron,brass,red,glass,lamp,slate,stone,windowGlass,luminous,deck} from './quayKit.js'
import {chalet,rail,radial,copper,cream,berry,indigo,ochre} from './quayForms.js'
import {footing} from './quayVillage.js'

const frost=[.926,.949,.978],blue=[.227,.421,.541]
function dome(f,r){
  // Two half-shells separated by a real slit for the projecting telescope.
  const pt=(u,v,w=r)=>[w*Math.cos(v)*Math.sin(u),w*Math.sin(v),w*Math.cos(v)*Math.cos(u)]
  for(let i=0;i<32;i++){
    const a=tau*(i+1)/34,b=tau*(i+2)/34
    for(let j=0;j<10;j++){
      const h=j*Math.PI/20,k=(j+1)*Math.PI/20
      const verts=[pt(a,h),pt(b,h),pt(b,k)]
      if(j<9)verts.push(pt(a,k))
      f.face(verts,i%4===0?[.791,.864,.898]:frost)
      if(i%3===0||i===31)f.beam(pt(a,h,r+.05),pt(a,k,r+.05),.153,iron)
      if(j===4)f.beam(pt(a,h,r+.07),pt(b,h,r+.07),.125,blue)
    }
  }
  f.ring(0,0,-1,r*1.05,.28,r*1.05,red,48)
  f.ring(0,0,.28,r*.95,.28,0,ink,48)
  const eye=[0,r*.781,r*1.107],base=[0,1,0]
  f.beam(base,eye,2.27,iron)
  f.beam([0,r*.58,r*.786],eye,2.59,indigo)
  f.beam([0,r*.74,r*1.051],eye,2.83,brass)
}

function observatory(kit,ground){
  // Walkway follows the ridge above the calving front. A structural
  // collar carries the dome above a glazed circular viewing floor.
  const x=8241,z=-9881,y=1321
  const f=kit.frame(x,y,z,.38)
  f.shadow(0,0,61,59)
  for(const [h,w,t,r,c,k] of [
    [-18,26,1,24,iron,stone],[1,24,3,27,chalk],[3,27,3,0,blue],
    [3,21,11,21,indigo,slate],[11,21,13,25,frost],[13,25,13,0,iron],
    [13,21,22,21,glass,windowGlass],[22,22,24,23,red],[24,23,24,0,frost],
    [24,16.4,27,16.4,blue]])f.ring(0,0,h,w,t,r,c,40,k)
  const upper=kit.frame(x,y+27,z,.38)
  dome(upper,16)
  for(let i=0;i<32;i++){
    const a=i*tau/32,b=(i+1)*tau/32
    f.box(...radial(21.12,17.4,a),.313,9.24,.411,frost,0,a)
    f.box(...radial(21.12,7.2,a),2.74,2.79,.289,i%3?glass:lamp,i%3?windowGlass:luminous,a)
    rail(f,radial(24.68,13,a),radial(24.68,13,b),1.51,iron)
    if(i%2===0)f.beam(radial(20.67,7.17,a),radial(24.69,12.21,a),.68,red)
  }
  for(const k of sides){
    for(let i=0;i<3;i++){
      const u=x+k*(45+31*i),v=z-14+i*9
      const hut=kit.frame(u,0,v,-k*.26)
      footing(hut,19,16,ground)
      chalet(hut,19,16,i%2?2:3,i===1?indigo:berry)
      hut.prop('lantern',6,0,9.91)
    }
  }
  // A cantilevered, braced bridge with semicircular end deck.
  const deckY=3.42
  f.box(0,deckY-.36,62,7.26,.74,72,iron,deck)
  for(const k of sides){
    rail(f,[k*3.42,deckY,27],[k*3.42,deckY,98],1.47,red)
    for(let i=0;i<8;i++){
      const t=28+8.58*i
      f.beam([k*3.17,deckY-.46,t],[k*3.17,deckY-5.46,t+4.29],.437,frost)
      f.beam([k*3.17,deckY-.46,t+8.58],[k*3.17,deckY-5.46,t+4.29],.437,frost)
      f.prop('lantern',k*3.11,deckY,t)
      if(i%2===1){
        const [a,,b]=f.at(k*3.17,0,t)
        f.beam([k*3.17,-1.73,t],[k*3.17,ground(a,b)-y-2.2,t],1.16,iron)
      }
    }
    f.beam([k*3.17,-2.02,31],[k*3.17,-2.02,98],.69,red)
    f.beam([k*3.17,-19,88],[k*3.17,deckY-1,109],1.21,iron)
  }
  f.ring(0,105,deckY-2.29,10.9,deckY,12.81,red,36)
  f.ring(0,105,deckY,12.81,deckY,0,blue,36,deck)
  for(let i=0;i<28;i++){
    const a=i*tau/28,b=(i+1)*tau/28
    if(i===13||i===14)continue
    const p=a=>[12.4*Math.sin(a),deckY,105+12.4*Math.cos(a)]
    rail(f,p(a),p(b),1.71,chalk)
    if(i%4===0)f.prop('bench',10*Math.sin(a),deckY,105+10*Math.cos(a),a+Math.PI)
  }
  // A smaller telescope dome on the refuge side of the lake.
  const obs=kit.frame(8867,1314,-7351,.89)
  obs.ring(0,0,-34,12,2,10,blue,24,stone)
  obs.ring(0,0,2,10,8,10,glass,24,windowGlass)
  obs.ring(0,0,8,11,8,0,iron,24)
  for(let j=0;j<16;j++)obs.box(...radial(10,5,tau*j/16),.3,6,.35,cream)
  dome(kit.frame(8867,1322,-7351,.89),9.72)
}

function cableCar(){
  const f=new Forge()
  f.box(berry,0,-6.31,0,4.34,1.49,5.76)
  f.box([.06,.188,.251,1],0,-4.7,0,4.28,1.85,5.64)
  f.box(frost,0,-3.53,0,4.64,.49,6.06)
  f.box(ink,0,-3.15,0,3.76,.28,4.68)
  for(const s of sides){
    for(let j=-2;j<=2;j++)f.box(frost,2.13*s,-4.68,j*1.34,.196,2,.153)
    f.box(red,0,-4.61,2.83*s,.16,2,.142)
    f.rod(iron,[0,-3.22,s*1.78],[0,-.26,0],.24)
    f.pipe(ink,0,-.013,.35*s,.35,.524,Math.PI/2)
  }
  return f.geometry()
}
function tram(kit,ground,light,group){
  const x=8760,z=-7302,dx=-760,dz=382
  const a=Math.atan2(dx,dz),length=Math.hypot(dx,dz)
  const f=kit.frame(x,0,z,a)
  // Track heights are in absolute world metres at each surveyed pylon.
  const track=[[0,1315],[.25,1328],[.51,1369],[.72,1444],[.90,1579],[1,1569]]
  function height(t){
    let i=1
    while(i<track.length-1&&track[i][0]<t)i++
    const [u,y]=track[i-1],[v,b]=track[i],s=(t-u)/(v-u)
    return y+(b-y)*s-87*(v-u)*s*(1-s)
  }
  for(let j=0;j<track.length;j++){
    const [t,y]=track[j],v=t*length,h=ground(x+t*dx,z+t*dz)
    const end=j===0||j===track.length-1
    if(end){
      const station=kit.frame(x+t*dx,y-7.41,z+t*dz,a)
      station.box(0,-(y-h)/2,0,21.44,y-h+3,17.59,iron,stone)
      station.box(0,-.38,0,30,.83,22.5,red)
      station.box(0,8.81,0,30,.87,22.5,frost)
      station.box(0,10.26,0,23.42,2.18,19.16,indigo)
      for(const k of sides){
        station.box(k*13.43,4.27,0,.81,8.79,21,glass,windowGlass)
        for(let i=-2;i<=2;i++)station.box(k*13.43,4.27,i*5.1,.94,8.79,.51,red)
      }
      station.shadow(0,0,38,29)
    }else{
      f.box(0,y+.42,v,17,1.59,1.72,red)
      for(const k of sides){
        const bottom=h-7.7
        f.beam([k*4.4,bottom,v],[k*1.11,y,v],.884,iron)
        f.beam([k*1.48,y-6.75,v],[k*7.51,y-.22,v],.679,cream)
        for(let n=0;n<6;n++){
          const x=n/6,u=(n+1)/6
          f.beam([k*(4.4-3.29*x),bottom+x*(y-bottom),v],[-k*(4.4-3.29*u),bottom+u*(y-bottom),v],.29,frost)
        }
      }
    }
    if(j===0)continue
    const [u]=track[j-1]
    for(let i=0;i<20;i++){
      const start=u+(t-u)*i/20,end=u+(t-u)*(i+1)/20
      for(const k of sides)f.beam([6*k,height(start),start*length],[6*k,height(end),end*length],.141,ink)
    }
  }
  const cars=new T.InstancedMesh(cableCar(),marineMaterial(light),12)
  cars.name='Glacier aerial tramway'
  cars.boundingSphere=new T.Sphere(new T.Vector3(x+dx*.5,1440,z+dz*.5),489)
  group.add(cars)
  const tmp=new T.Object3D()
  tmp.rotation.y=a
  const update=time=>{
    for(let i=0;i<cars.count;i++){
      const k=(i/6+time*.0058)%2,t=k<1?k:2-k
      const side=k<1?1:-1,turn=3*Math.PI/length
      // The return wheel carries a cabin around a smooth six-metre
      // semicircle inside the station, then onto the opposite track.
      const phase=Math.min(1,Math.min(t,1-t)/turn)*Math.PI/2
      const travel=Math.min(1,Math.max(0,(t-turn)/(1-2*turn)))
      const along=travel*length+(t<.5?-6:6)*Math.cos(phase)
      tmp.position.set(...f.at(6*side*Math.sin(phase),height(travel),along))
      tmp.rotation.y=a+(t<.5?1:-1)*side*(phase-Math.PI/2)
      tmp.updateMatrix();cars.setMatrixAt(i,tmp.matrix)
    }
    cars.instanceMatrix.needsUpdate=true
  }
  update(0)
  return update
}

export function glacierCamp(kit,ground,light,group){
  observatory(kit,ground)
  const village=[[8783,-7331],[8785,-7356],[8813,-7367],[8845,-7378],[8855,-7308],[8829,-7298],
    [8800,-7282],[8843,-7268],[8865,-7259],[8832,-7236],[8856,-7227],[8882,-7223]]
  for(const [i,[x,z]] of village.entries()){
    const f=kit.frame(x,0,z,.37*Math.cos(i))
    footing(f,14,13,ground)
    chalet(f,14,13,[0,2,3][i%3],[red,indigo,ochre,copper][i%4])
    f.prop('lantern',5,0,8)
  }
  return tram(kit,ground,light,group)
}

import * as T from 'three'
import {F} from './urbanMaterial.js'
import {footprint} from './urbanEdge.js'
import {steel,pearl,sand,stone,metal,ink,gold,blue,aqua,oxide,pool,copper,green,wood,red} from './urbanSkyline.js'
const creamStone=[.847,.699,.514],sea=[.053,.43,.484],ivory=[.978,.902,.721],citrus=[.999,.414,.087],orchid=[.766,.119,.264],pistachio=[.351,.6,.218]
const sides=[-1,1],tau=Math.PI*2
const paint=[citrus,orchid,sea,gold,aqua,red]
const rides=[1707,-23,.13],wheel=[1420,243,0],deck=15.28
// Closed 3-D spline, equal arclength ties. The train and rails use the
// same centreline, including the elevated turn over the entrance pavilion.
const coaster=new T.CatmullRomCurve3([
  [-93,8,11],[-83,9,-36],[-44,29,-54],[-9,36,-37],[35,7,-42],[83,20,-28],
  [94,23,11],[68,11,38],[38,6,25],[25,16,-2],[4,11,-7],[-24,6,21],[-58,9,36]
].map(p=>new T.Vector3(...p)),true)
coaster.arcLengthDivisions=2400
const circuit=coaster.getLength()
function rail(t){
  const p=coaster.getPointAt(t),v=coaster.getTangentAt(t)
  const u=new T.Vector3(v.z,0,-v.x).normalize()
  return {p,v,u}
}
export function fairgrounds({open,close,b,s,fit,near,line,hit,tree,record,survey,ground,random}){
  const r=random(57133)
  function reserve(name,x,z,yaw,w,d,finish){
    if(survey.busy(footprint(x,z,yaw,w,d)))throw Error('Occupied civic parcel '+name)
    record.sites.push({name,x,z,yaw,w,d})
    open(x,deck,z,yaw,w,d,ground(x,z),finish)
  }
  function parasol(x,z,color,y=0){
    b(x,y+2.96,z,4.74,1.35,4.74,color,0,'cone')
    s(x,y+2.34,z,4.78,.23,4.78,ivory,0,'drum')
    s(x,y+1.26,z,.122,2.53,.123,metal)
    s(x,y+.91,z,1.87,.21,1.87,pearl,0,'drum')
    for(const k of sides)s(x+1.54*k,y+.42,z,.74,.85,1.04,wood)
  }
  function row(u,z,n){
    for(let i=0;i<n;i++){
      const x=u+10.31*i,c=paint[i%paint.length]
      b(x,1.81,z,8.51,3.62,5.25,c,F.shop)
      hit(x,z,8.5,5.2,5.23)
      for(const k of sides){
        b(x,4.24,z+1.59*k,9.05,.24,3.67,ivory,0,'box',0,0,.34*k)
        s(x,2.51,z+k*2.66,6.54,1.44,.148,ink)
        s(x,1.71,z+k*2.98,6.92,.19,.85,ivory)
        for(let j=0;j<8;j++)s(x+(j-3.5)*.95,3.23,z+3.14*k,.94,.164,1.21,j%2?c:pearl,0,'box',0,0,.24*k)
      }
      parasol(x,z+7.45,c)
    }
  }
  function alley(x,z,n,dx,dz){
    for(let i=0;i<n;i++){
      const u=x+dx*i,v=z+dz*i
      if(i%3!==1)tree(u,v,7.42+4*r())
      else{
        s(u,2.64,v,.173,5.28,.174,steel)
        s(u,5.34,v,.681,.974,.683,ivory,F.lamp,'octagon')
        s(u,5.91,v,.783,.36,.78,ink,0,'cone')
      }
    }
  }

  reserve('Switchback park',...rides,220,146)
  for(const k of sides){
    b(k*49,.09,-9,91,.18,51,green,F.lawn,'drum')
    alley(-102,k*66,16,13,0)
    alley(k*104,-51,10,0,11.8)
  }
  const total=204
  let last=rail(0)
  for(let i=1;i<=total;i++){
    const next=rail(i/total),p=next.p
    for(const k of sides){
      const a=last.p.clone().addScaledVector(last.u,k*1.69),d=p.clone().addScaledVector(next.u,k*1.69)
      line(...a.toArray(),...d.toArray(),.53,citrus)
      if(i%4===0)line(d.x,d.y-.14,d.z,d.x+next.u.x*k*1.82,.06,d.z+next.u.z*k*1.82,.719,sea)
    }
    line(p.x-next.u.x*2,p.y-.16,p.z-next.u.z*2,p.x+next.u.x*2,p.y-.16,p.z+next.u.z*2,.39,ivory)
    line(last.p.x,last.p.y-.84,last.p.z,p.x,p.y-.84,p.z,1.14,orchid)
    if(i%3===0){
      b(p.x,p.y-1.12,p.z,.47,.47,.47,gold,F.lamp,'tank')
      hit(p.x,p.z,7.9,7.9,p.y+2.73)
    }
    if(i%12===0){
      for(const k of sides)line(p.x+next.u.x*k*3.5,.21,p.z+next.u.z*k*3.5,p.x-next.u.x*k*1.72,p.y-.5,p.z-next.u.z*k*1.72,.34,metal)
    }
    last=next
  }
  row(-66,49,6);row(46,49,5)
  for(let i=0;i<12;i++){
    const a=i*tau/12
    tree(Math.sin(a)*12-55,Math.cos(a)*11-12,5+r()*7)
    tree(Math.sin(a)*10+57,Math.cos(a)*12-13,6+r()*6)
    const x=55+Math.cos(a)*8,z=-12+Math.sin(a)*8
    s(x,.53,z,5,1.24,5,green,0,'dome')

  }
  for(const k of sides){
    b(k*55,.43,-12,19,.76,19,ivory,0,'drum')
    b(k*55,.88,-12,17,.19,17,pool,F.water,'drum')
    b(k*55,2.4,-12,1.11,3.21,1.11,pearl,0,'tank')
    b(k*55,4,-12,6.14,1.7,6.14,pearl,0,'flare')
  }
  b(0,9,48,30,3.8,5.44,sea,F.banner)
  for(const k of sides)b(12*k,4.26,48,1.8,8.52,2.05,copper)
  hit(0,48,31,6,11)
  close()

  reserve('Tide pools',1362,89,.35,113,95)
  b(-6,.62,0,72,1.24,58,ivory,0,'drum')
  b(-6,1.29,0,66,.33,52,pool,F.water,'drum')
  for(let i=0;i<24;i++){
    const a=i*tau/24,u=-6+42*Math.sin(a),v=34*Math.cos(a)
    if(i<12&&i>3)continue
    parasol(u,v,paint[i%6])
  }
  // Paired helical flumes descend around a central tower.
  for(let k=0;k<2;k++){
    for(let i=0;i<=75;i++){
      const f=i/75,a=f*8+k*Math.PI,H=20-17.85*f,offset=18-6*f
      const x=20+Math.sin(a)*offset,z=Math.cos(a)*offset
      b(x,H,z,2.9,.66,3.05,k?citrus:sea,0,'box',a+Math.PI*.5,0,.132)
      for(const d of sides)s(x+Math.sin(a)*1.27*d,H+.39,z+Math.cos(a)*1.27*d,.39,.88,2.71,pearl,0,'box',a+Math.PI*.5,0,.132)
      if(i%13===0)b(x,H*.5,z,.81,H,.81,steel,0,'tank')
    }
  }
  b(20,19.48,0,6.92,.74,38,wood)
  for(const k of sides)b(20,9.52,k*12,1.65,19,1.62,metal)
  b(20,22.27,0,8.4,1.62,39,pearl,0,'vault')
  alley(-52,-39,8,0,11)
  alley(51,-39,8,0,11)
  hit(20,0,41,43,23.2)
  close()

  reserve('Sunset theatre',1944,5,-.56,96,89)
  b(0,.54,-15,49,1.08,32,wood,0,'drum')
  for(let k=0;k<12;k++){
    const rad=20+1.83*k
    for(let i=-11;i<=11;i++){
      const a=i*.0952,x=rad*Math.sin(a),z=rad*Math.cos(a)-6,h=1.16+k*.54
      b(x,h*.5,z,rad*.096,h,1.78,sand,0,'box',a)
      if(i%6)s(x,h+.27,z,rad*.089,.54,1,i%3?oxide:wood,F.seat,'box',a)
    }
  }
  b(0,8.56,-30,41,17,1.6,ink)
  b(0,9.56,-29,36,13,.52,ivory,F.banner)
  for(const k of sides){
    b(20*k,6.14,-16,1.55,12.28,1.55,metal)
    line(20*k,12,-16,0,19,-16,.73,ivory)
    b(10*k,15.81,-19,21.6,.63,19,sea,0,'box',0,-.338*k)
    alley(43*k,-34,7,0,10.7)
  }
  hit(0,-20,48,30,19.85);hit(0,17,73,33,7.94)
  close()

  reserve('Orangerie',1570,-242,-.1,96,110,F.lawn)
  for(const k of [-1,0,1]){
    const u=k*23
    b(u,5.31,-6,22,10.64,68,sea,F.curtain)
    b(u,10.48,-6,22.46,k?13:23,69,aqua,F.glass,'vault')
    for(let j=-4;j<=4;j++)s(u,10.43,-6+8.35*j,23.4,k?14:24,.59,pearl,0,'vault')
    for(const j of sides)b(u+j*10.77,5.46,-6,1,11.04,68,pearl)
    hit(u,-6,23,71,k?17.7:22.94)
  }
  alley(-40,39,9,10,0);alley(-40,-47,9,10,0)
  close()

  reserve('Mariners hall',1289,-70,-.1,82,72)
  b(0,6,-8,58,12,37,creamStone,F.deco)
  b(0,13,-8,61,2.44,40,copper)
  b(0,13.87,-8,29,33,29,sea,F.glass,'dome')
  for(let i=-6;i<=6;i++)b(i*4.33,5.97,13,1.3,11.95,1.3,ivory,0,'drum')
  b(0,12.19,13,57,.83,4.82,ivory)
  hit(0,-8,61,45,30)
  row(-27,22,6)
  close()

  reserve('Sky wheel',...wheel,88,36)
  for(const k of sides)for(const j of sides){
    line(j*14,0,k*11,0,43,k*5,1.26,ivory)
    b(j*14,1,k*11,4.4,2,4.4,metal)
  }
  b(0,43,0,4.7,4.7,14,sea,0,'tank',0,0,Math.PI*.5)
  for(const k of sides){
    b(k*30,.242,0,15,.48,25,green,F.lawn)
    for(const m of sides)tree(32*k,8*m,9+r()*4)
    b(k*30,2.21,1,10,4.41,7,sea,F.ribbon)
    b(k*30,5.09,1,11,1.77,8,ivory,0,'vault')
    for(let j=0;j<4;j++)b(k*30+(j-1.5)*2.65,3.72,5.5,2.66,.35,2.83,j%2?ivory:orchid,0,'box',0,0,.26)
  }
  hit(0,0,78,17,83)
  close()
}


// All the moving gondolas, wheel spokes and train cars fit in one draw.
// Cabins stay vertical. Wheels and rails share one world transform.
export function strandRides(city,light){
  const vs=`
    varying vec3 vP,vN,tint;
    void main(){
      vP=(instanceMatrix*vec4(position,1.)).xyz;
      vN=normalize(mat3(instanceMatrix)*normal);tint=instanceColor;
      gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
    }`
  const fs=`
    varying vec3 vP,vN,tint;
    void main(){
      vec3 c=tint*(vec3(.56,.61,.65)+.65*uWarm*max(0.,dot(normalize(vN),uSun)));
      if(tint.r>.9)c+=tint*.39;
      gl_FragColor=vec4(air(c*(1.-planeShadow(vP)),vP),1.);
    }`
  const mesh=new T.InstancedMesh(new T.BoxGeometry(),light.material(vs,fs),520)
  mesh.instanceMatrix.setUsage(T.DynamicDrawUsage)
  mesh.name='Headland wheel and coaster'
  mesh.frustumCulled=false;city.add(mesh)
  const obj=new T.Object3D(),color=new T.Color()
  let count=0
  function put(x,y,z,w,h,d,c,yaw=0,roll=0,pitch=0){
    obj.position.set(x,y+deck,z);obj.scale.set(w,h,d);obj.rotation.set(pitch,yaw,roll,'YXZ')
    obj.updateMatrix()
    mesh.setMatrixAt(count,obj.matrix);mesh.setColorAt(count++,color.setRGB(...c))
  }
  function animate(time){
    count=0
    const n=32,r=36
    for(let i=0;i<n;i++){
      const a=i*tau/n+time*.092,mid=a+Math.PI/n
      for(const k of sides){
        const z=wheel[1]+k*2.91
        put(wheel[0]+r*Math.cos(mid),43+r*Math.sin(mid),z,7.29,.639,.63,ivory,0,mid+Math.PI/2)
        put(wheel[0]+r*.5*Math.cos(a),43+r*.5*Math.sin(a),z,36,.265,.258,sea,0,a)
        put(wheel[0]+r*Math.cos(a),43+r*Math.sin(a),z,.93,.89,.96,i%2?gold:ivory)
      }
      const x=wheel[0]+r*Math.cos(a),y=43+r*Math.sin(a)
      put(x,y,wheel[1],.35,.35,6.6,metal)
      put(x,y-2,wheel[1],3.52,3.35,3.93,blue)
      put(x,y-3.34,wheel[1],3.98,1.32,4.27,paint[i%6])
      put(x,y-.4,wheel[1],3.91,.56,4.32,pearl)
    }
    const c=Math.cos(rides[2]),s=Math.sin(rides[2])
    for(let j=0;j<7;j++){
      const {p,v}=rail(((time*18+53-j*3.49)%circuit+circuit)%circuit/circuit)
      const x=rides[0]+p.x*c+p.z*s,z=rides[1]+p.z*c-p.x*s
      const a=rides[2]+Math.atan2(v.x,v.z),tilt=-Math.asin(v.y)
      put(x,p.y+.76,z,3.89,1.25,3.34,orchid,a,0,tilt)
      put(x,p.y+1.31,z,3.88,.34,3.33,gold,a,0,tilt)
      put(x,p.y+1.7,z,3.17,.78,1.43,ink,a,0,tilt)
    }
    mesh.count=count
    mesh.instanceMatrix.needsUpdate=mesh.instanceColor.needsUpdate=true
  }
  animate(0)
  return eye=>{
    mesh.visible=Math.hypot(eye.x-1530,eye.z-60)<6300
    if(mesh.visible)animate(light.u.uTime.value)
  }
}

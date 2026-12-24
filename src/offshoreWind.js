import * as T from 'three'
import {Forge,tau,sides,white,ice,grey,iron,ink,red,signal,gold,teal,instances,visible} from './offshoreKit.js'
import {swellGLSL} from './swells.js'

import {serviceDeck,stationStyle,hubGear} from './offshoreStation.js'

const hub=128,bladeLength=79,yaw=.486
const point=(r,y,a)=>[r*Math.sin(a),y,r*Math.cos(a)]

function turbine(distant=false,close=false){
  const f=new Forge()
  if(distant){
    f.cone(gold,-3,6.3,16,5.78,8)
    f.cone(white,16,5.37,126.6,2.95,9)
    f.pipe(iron,0,16,0,8.13,.88)
    f.box(white,0,hub,-2.62,8.53,7.58,16.19)
    f.box(signal,0,hub+4.71,-8.91,1.46,1.46,1.46)
    return f.geometry()
  }
  f.cone(iron,-5,6.23,1.7,6.19,close?48:18)
  f.cone(gold,1.7,6.19,13.8,5.79,close?48:18)
  f.cone(ink,5.8,6.083,6.49,6.069)
  f.cone(gold,13.8,5.79,16,7.98,close?48:18)
  f.pipe(iron,0,16.19,0,8.25,.47)
  f.cone(ice,16.4,5.26,19.86,5.26)
  f.cone(white,19.86,5.26,126.6,2.95,close?64:24)
  for(const h of [20,46,74,102,123])
    f.pipe(ice,0,h,0,5.39-(h-20)*.02165,.335)
  for(let i=0;i<18;i++){
    const a=tau*i/18,b=tau*(i+1)/18
    f.rod(gold,point(7.91,16.39,a),point(7.91,18.04,a),.151)
    for(const y of [17.2,18.03])f.rod(gold,point(7.91,y,a),point(7.91,y,b),.118)
    if(!(i%3))f.rod(iron,point(5.75,12.68,a),point(7.85,16.09,a),.28)
  }
  for(const s of sides){
    f.pipe(iron,s*1.28,7.96,7.82,.299,16.6)
    f.box(gold,s*1.28,13.04,7.82,.624,1.14,.625)
    f.box(gold,s*.6,9.28,8.14,.185,18.41,.199)
  }
  for(let i=0;i<28;i++)f.box(ice,0,1+.554*i,8.14,1.176,.1,.15)
  f.box(iron,0,18.56,5.03,2.35,4.25,.71)
  f.box(white,0,18.56,5.467,1.89,3.77,.163)
  f.box(teal,0,20.94,5.29,2.43,.43,.917)

  // Service deck, nacelle service vents, twin warning lights and anemometer.
  f.pipe(iron,0,124.47,0,3.34,.72)
  f.box(white,0,hub,-2.62,8.53,7.58,16.19)
  f.box(ice,0,hub-2.7,-2.74,8.66,1.38,16.28)
  f.box(grey,0,hub,-10.78,7.34,5.42,.44)
  for(const s of sides){
    f.box(teal,s*4.28,hub-.94,-2.69,.15,1.03,16.2)
    f.box(grey,s*4.339,hub+1.31,-6.91,.132,2.46,5.03)
    for(let i=0;i<6;i++)f.box(ice,s*4.41,hub+.36+i*.369,-6.91,.16,.14,4.89)
    f.pipe(iron,2.98*s,hub+4.13,-8.91,.247,.85)
    f.ball(signal,2.98*s,hub+4.77,-8.91,.51)
  }
  f.box(ice,0,hub+4.189,-3.21,6.17,.92,6.23)
  f.pipe(iron,0,hub+5.39,-7.49,.14,3.41)
  f.box(iron,0,hub+6.95,-7.49,2.63,.132,.15)
  f.pipe(ice,0,hub,5.89,3.53,3.31,Math.PI/2)
  if(close)serviceDeck(f)
  return f.geometry()
}

// At each blade station, chord, sweep and thickness change independently.
// The leading edge twists into the cylindrical root. The tip bends upwind.
const stations=[
  [2.3,1.53,0,1.54],[6.7,1.77,0,1.52],[11,2.59,-.29,1.37],[16,3.21,-.49,1.15],
  [23,3.72,-.74,.896],[36,3.23,-.46,.719],[53,2.4,.21,.515],
  [65,1.77,.93,.368],[69,1.56,1.259,.322],[73,1.291,1.645,.273],
  [77.5,.867,2.17,.162],[bladeLength,.172,2.52,.076]
]
function rotor(distant=false,close=false){
  const f=new Forge()
  if(distant){
    f.pipe(white,0,0,1,3.82,7.79,Math.PI/2)
    for(let i=0;i<3;i++){
      const a=tau*i/3,s=Math.sin(a),c=Math.cos(a)
      const pt=(x,y)=>[x*c-y*s,y*c+x*s,2.39*(y/bladeLength)**2]
      let last
      for(const [y,w,u] of stations){
        const segment=[pt(u-w,y),pt(u+w,y)]
        if(last)f.face((y===69||y>73)?red:white,last[0],last[1],segment[1],segment[0])
        last=segment
      }
    }
    return f.geometry()
  }
  f.ball(white,0,0,1.05,3.85,3.85,5.2)
  f.pipe(ice,0,0,-.48,3.86,.618,Math.PI/2)
  const profile=[],segments=close?24:8
  for(let i=0;i<stations.length;i++){
    const end=stations[i],start=stations[i-1]
    if(i&&close)for(const t of [.25,.5,.75])profile.push(start.map((v,k)=>v+(end[k]-v)*t))
    profile.push(end)
  }
  if(close)hubGear(f)
  for(let b=0;b<3;b++){
    const a=tau*b/3,c=Math.cos(a),s=Math.sin(a)
    let last
    for(const [y,w,u,h] of profile){
      const path=[]
      for(let j=0;j<segments;j++){
        const angle=tau*j/segments,dx=Math.cos(angle),x=u+dx*w
        const z=Math.sin(angle)*h*(1-.33*dx)+dx*h*.476+2.39*(y/bladeLength)**2
        path.push([x*c-y*s,y*c+x*s,z])
      }
      if(last){
        const col=((y>65&&y<=69)||y>73)?red:y<=6.7?ice:white
        for(let j=0;j<segments;j++)f.face(col,last[j],path[j],path[(j+1)%segments],last[(j+1)%segments])
      }
      last=path
    }
  }
  return f.geometry()
}

// Project a soft silhouette onto the moving water using the very same
// instance transforms as the rotors. Subdivide long grazing projections.
function shadow(scene,light,blades,n){
  const pos=[],edge=[],ix=[]
  for(let j=0;j<(blades?3:1);j++){
    const a=j*tau/3,steps=blades?54:91
    for(let k=0;k<=steps;k++){
      const t=k/steps
      const y=blades?t*bladeLength:t*hub
      const radius=blades?1.29+11.8*(1.-t)*Math.sqrt(t):7.1-t*2.64
      const base=pos.length/3
      for(const side of sides){
        const x=side*radius
        pos.push(x*Math.cos(a)-y*Math.sin(a),x*Math.sin(a)+y*Math.cos(a),0)
        edge.push(side)
      }
      if(k)ix.push(base-2,base-1,base,base,base-1,base+1)
    }
  }
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(pos,3))
  g.setAttribute('edge',new T.Float32BufferAttribute(edge,1))
  g.setIndex(ix)
  const m=light.material(`
    uniform vec3 uSun;
    uniform float uTime;
    attribute float edge;
    varying vec2 vEdge;
    ${swellGLSL}
    void main(){
      vec3 p=(instanceMatrix*vec4(position,1.)).xyz;
      ${blades?'':'p.xz=instanceMatrix[3].xz+normalize(vec2(uSun.z,-uSun.x))*position.x;'}
      vec2 offset=uSun.xz*p.y/max(.05,uSun.y);
      p.xz-=offset;
      vEdge=vec2(edge,length(offset));
      p.y=(1.-smoothstep(585.,995.,distance(p.xz,cameraPosition.xz)))*seaHeight(p.xz,uTime)+.105;
      gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);
    }`,`
    varying vec2 vEdge;
    void main(){
      float penumbra=1.-smoothstep(.33,1.,abs(vEdge.x));
      float distanceFade=1.-smoothstep(105.,1300.,vEdge.y);
      gl_FragColor=vec4(.019,.068,.116,.423*penumbra*distanceFade);
    }`,{},{transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetUnits:-2,polygonOffsetFactor:-1})
  const mesh=instances(scene,g,m,n,blades?'Rotor shadows':'Tower shadows')
  mesh.renderOrder=3
  return mesh
}

export class WindFarms{
  sites=[]
  constructor(scene,light,ground,random,mat){
    const rand=random(17653)
    for(const [x,z,cols,rows,dx,dz,style] of [
      [-855,8490,3,4,-448,-475,0],[1820,9360,3,3,421,453,1],[-2690,5280,2,3,457,480,2]
    ])for(let i=0;i<cols;i++)for(let j=0;j<rows;j++){
      const u=x+i*dx+j*31,v=z+j*dz-i*79
      if(ground(u,v)>-18)continue
      const base=new T.Matrix4().makeRotationY(yaw)
      base.setPosition(u,0,v)
      const axle=base.clone().multiply(new T.Matrix4().makeTranslation(0,hub,8.31))
      this.sites.push({x:u,z:v,style,phase:rand()*tau,rate:.766+rand()*.119,base,axle})
    }
    const n=this.sites.length
    this.towers=this.sites.map(({x,z})=>[x,z,8.3,hub+bladeLength])
    this.styles=[0,1,2].map(i=>instances(scene,stationStyle(i),mat,n,'Wind park service equipment'))
    this.styleCount=[0,0,0]
    this.midTower=instances(scene,turbine(),mat,n,'Turbine towers mid range')
    this.midBlade=instances(scene,rotor(),mat,n,'Turbine rotors mid range')
    this.stems=instances(scene,turbine(false,true),mat,n,'Offshore turbine towers')
    this.rotors=instances(scene,rotor(false,true),mat,n,'Twisted turbine blades')
    this.horizon=instances(scene,turbine(true),mat,n,'Distant towers')
    this.blades=instances(scene,rotor(true),mat,n,'Distant blades')
    this.towerShade=shadow(scene,light,false,n)
    this.rotorShade=shadow(scene,light,true,n)
    this.spin=new T.Matrix4()
  }
  update(eye,low,t){
    let total=0,near=0,far=0,mid=0
    this.styleCount.fill(0)
    for(const s of this.sites){
      const d=Math.hypot(eye.x-s.x,eye.y-hub,eye.z-s.z)
      if(d>(low?5600:10900))continue
      const rotation=this.spin.makeRotationZ(s.phase+t*s.rate).premultiply(s.axle)
      if(d>(low?1030:1950)){
        this.horizon.setMatrixAt(far,s.base);this.blades.setMatrixAt(far++,rotation)
      }else if(d>(low?215:485)){
        this.midTower.setMatrixAt(mid,s.base);this.midBlade.setMatrixAt(mid++,rotation)
      }else{
        this.styles[s.style].setMatrixAt(this.styleCount[s.style]++,s.base)
        this.stems.setMatrixAt(total,s.base);this.rotors.setMatrixAt(total++,rotation)
      }
      if(d<(low?1570:3670)){
        this.towerShade.setMatrixAt(near,s.base);this.rotorShade.setMatrixAt(near++,rotation)
      }
    }
    for(let i=0;i<3;i++)visible(this.styles[i],this.styleCount[i])
    visible(this.midTower,mid);visible(this.midBlade,mid)
    visible(this.horizon,far);visible(this.blades,far)
    visible(this.stems,total);visible(this.rotors,total)
    visible(this.towerShade,near);visible(this.rotorShade,near)
  }
}

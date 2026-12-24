import * as T from 'three'

// Road centreline coordinates shared by the pavement, signal controller
// and traffic. One complete green wave takes 14 seconds per block.
export const roadX=i=>1378+144*i,roadZ=j=>-4710+140*j
export const interval=14
const sides=[-1,1]
const paint=[
  [.803,.826,.833],[.596,.64,.69],[.222,.273,.303],[.068,.195,.367],[.801,.204,.069],
  [.898,.557,.098],[.903,.905,.854],[.534,.065,.055],[.101,.115,.133],[.058,.324,.31]
]
const vertex=`
attribute vec4 finish;
uniform float uLow;
varying vec3 point,n,body;
varying float kind;
void main(){
  point=(instanceMatrix*vec4(position,1.)).xyz;
  n=mat3(instanceMatrix)*normal;
  body=finish.w<.5?instanceColor*finish.rgb:finish.rgb;
  kind=finish.w;
  float d=distance(instanceMatrix[3].xyz,cameraPosition);
  float limit=mix(1260.,540.,uLow);
  point=mix(point,instanceMatrix[3].xyz, smoothstep(.86*limit,limit,d));
  gl_Position=projectionMatrix*viewMatrix*vec4(point,1.);
}`
const fragment=`
varying vec3 point,n,body;
varying float kind;
void main(){
  vec3 N=normalize(n);
  float occl=cityShade(point+N*.5);
  vec3 radiance=body*(vec3(.424,.484,.532)+.16*N.y+uWarm*max(0.,dot(N,uSun))*.81*(1.-occl));
  float dusk=1.-smoothstep(.6,.82,uWarm.g);
  if(kind<.5||abs(kind-2.)<.5){
    vec3 ray=reflect(normalize(point-cameraPosition),N);
    float weight=kind>1.5?.24:.048;
    radiance+=atmosphere(ray)*weight+uRadiance*pow(max(0.,dot(ray,uSun)),36.)*.57;
  }
  if(kind>2.5)radiance+=body*(.25+2.35*dusk);
  gl_FragColor=vec4(air(radiance*(1.-.21*occl),point),1.);
}`
const glass=[.04,.121,.167,2],rubber=[.027,.032,.039,1],silver=[.46,.497,.51,1]
const head=[1,.945,.794,3],brake=[1,.07,.034,3],white=[.875,.893,.906,1]
const shell=[1,1,1,0],deck=[.82,.83,.82,0],dark=[.085,.105,.137,1]
const cube=new T.BoxGeometry(),tyre=new T.CylinderGeometry(.5,.5,1,10).rotateZ(Math.PI/2)

// Cars face +Z in model space. Inset upper vertices form windshields,
// bonnet shoulders and the rake at the rear of the passenger cabin.
function bodywork(type){
  const bus=type===3,van=type===2,taxi=type===1
  const length=[4.36,4.55,5.42,10.43][type],w=bus?2.43:van?2.1:1.89
  const roof=bus?3.12:van?2.46:1.56,wheel=bus?.477:van?.396:.346
  const pos=[],finish=[],idx=[]
  function part(x,y,z,a,h,d,c,shape=cube,tuck=0,rake=0){
    const base=pos.length/3,v=shape.attributes.position
    for(let j=0;j<v.count;j++){
      const top=v.getY(j)>.49
      pos.push(x+v.getX(j)*(a-(top?tuck:0)),y+h*v.getY(j),z+v.getZ(j)*(d-(top?rake:0)))
      finish.push(...c)
    }
    for(const el of shape.index.array)idx.push(el+base)
  }
  const belt=bus?1.45:van?1.29:.94
  part(0,.19,0,w-.16,.29,length-.55,rubber)
  part(0,.5*(belt+.26),0,w,belt-.26,length,shell,cube,.086,.122)
  const mid=bus?0:van?-.355:-.189
  const cab=bus?length-.1:van?length-.91:length*.74
  part(0,(roof+belt)*.5,mid,w-.12,roof-belt,cab,glass,cube,bus?.033:.204,bus?.09:van?.57:1.07)
  part(0,roof+.051,mid,w-(bus?.07:.254),.121,cab-(bus?.087:van?.48:.984),bus?white:shell)
  part(0,.421,length*.5,w-.26,.188,.097,dark)
  part(0,.475,-length*.5,w-.13,.174,.09,silver)
  part(0,.526,length*.5+.051,.54,.115,.043,white)
  if(taxi)part(0,roof+.234,0,.627,.235,.39,head)
  if(bus){
    part(0,roof+.266,-.9,1.45,.432,4.18,silver)
    for(let j=-2;j<=2;j++)part(0,roof+.499,-.9+j*.711,1.21,.042,.28,dark)
  }
  if(van){
    part(0,1.826,-1.03,w-.096,1.29,2.938,deck,cube,.142,.17)
    for(const k of sides)part(k*.699,roof+.206,-.71,.084,.16,3.19,silver)
  }
  for(const k of sides){
    part(k*w*.339,bus?.828:.69,length*.5,.442,.204,.136,head)
    part(k*w*.367,bus?.937:.729,-length*.5,.372,bus?.689:.224,.138,brake)
    part(k*w*.506,belt+.21,mid+cab*.31,.256,.146,.187,deck)
    if(bus){
      for(let j=-4;j<=4;j++)part(k*(w*.5-.058),2.24,j*1.09,.069,1.69,.079,dark)
      part(k*w*.492,1.127,0,.079,.249,length-.42,white)
    }else if(!van)part(k*(w*.5-.085),1.248,mid,.118,.659,.124,dark)
    for(const j of sides){
      const zz=j*length*.327
      part(k*(w*.5-.048),wheel,zz,.28,wheel*2,wheel*2,rubber,tyre)
      part(k*(w*.5+.107),wheel,zz,.041,wheel*1.14,wheel*1.14,silver,tyre)
    }
  }
  const g=new T.BufferGeometry()
  g.setIndex(idx)
  g.setAttribute('position',new T.Float32BufferAttribute(pos,3))
  g.setAttribute('finish',new T.Float32BufferAttribute(finish,4))
  g.computeVertexNormals()
  return g
}

// Each row and each column is a continuous clockwise loop. Long sides
// occupy the through lane, short return links use the outside lane. Opposing
// vehicles therefore stay on different sides even where loops share a road.
function loop(i0,j0,i1,j1,horizontal){
  const dx=horizontal?4.8:1.88,dz=horizontal?1.88:4.8
  const x0=roadX(i0)+dx,x1=roadX(i1)-dx,z0=roadZ(j0)+dz,z1=roadZ(j1)-dz
  const corners=[[x0,z0],[x1,z0],[x1,z1],[x0,z1]],legs=[]
  for(let i=0;i<4;i++){
    const [x,z]=corners[i],[xx,zz]=corners[(i+1)%4]
    const n=i%2?j1-j0:i1-i0
    for(let k=0;k<n;k++){
      const a=k===0?x:x+Math.sign(xx-x)*(k*144-dx)
      const b=k===0?z:z+Math.sign(zz-z)*(k*140-dz)
      const c=k===n-1?xx:x+Math.sign(xx-x)*((k+1)*144-dx)
      const d=k===n-1?zz:z+Math.sign(zz-z)*((k+1)*140-dz)
      legs.push({x:a,z:b,u:c-a,v:d-b,turn:k===0})
    }
  }
  return legs
}

// Ease through a corner along a quadratic tangent to its two centre lines.
// Sampling absolute simulation time keeps positions stable across pauses,
// inspection camera jumps and changes in frame rate.
export function roadPose(legs,t,p){
  const n=legs.length
  t=(t%n+n)%n
  const j=Math.floor(t),f=t-j,next=legs[(j+1)%n],leg=legs[j]
  const corner=.051
  let dx=leg.u,dz=leg.v,x=leg.x+f*dx,z=leg.z+f*dz
  if(f<corner&&leg.turn||f>1-corner&&next.turn){
    const early=f<corner,a=early?legs[(j+n-1)%n]:leg,b=early?leg:next
    const s=(f+corner-(early?0:1))/(corner*2),q=1-s
    x=b.x+corner*(s*s*b.u-q*q*a.u)
    z=b.z+corner*(s*s*b.v-q*q*a.v)
    dx=a.u*q+b.u*s;dz=a.v*q+b.v*s
  }
  const bridge=x>1801&&x<2973&&Math.abs(z+2540)<39
  p.x=x;p.z=z;p.yaw=Math.atan2(dx,dz)
  p.y=22.25+(bridge?.595*Math.min(1,(39-Math.abs(z+2540))/13):0)
  p.pitch=bridge&&Math.abs(z+2540)>26?Math.atan(.595/13)*Math.sign((z+2540)*dz):0
  return p
}

export function traffic(city,light,lots,parked,random){
  const rand=random(938421),lines=[],fleet=[[],[],[],[]],meshes=[]
  for(const horizontal of [true,false])for(let k=0;k<(horizontal?25:16);k++){
    const line=lots.filter(({i,j})=>(horizontal?j:i)===k).map(({i,j})=>horizontal?i:j)
    if(!line.length)continue
    const a=Math.min(...line),b=Math.max(...line)+1
    const legs=horizontal?loop(a,k,b,k+1,true):loop(k,a,k+1,b,false)
    lines.push(legs)
    for(let j=0;j<legs.length;j++)for(let i=0;i<3;i++){
      if(rand()<(i===1?.17:.55))continue
      const phase=(horizontal?0:interval/2)+1.59+1.85*i+rand()*.365
      const choice=rand(),type=choice<.052?3:choice<.164?2:choice<.28?1:0
      const tint=type===1?paint[5]:type===3?paint[k%2?9:4]:paint[Math.floor(rand()*paint.length)]
      fleet[type].push({legs,offset:j-phase/interval,tint})
    }
  }
  const moving=fleet.reduce((n,f)=>n+f.length,0)
  for(const car of parked)fleet[car.type].push(car)
  const mat=light.material(vertex,fragment,{}, {side:T.FrontSide})
  const obj=new T.Object3D(),color=new T.Color(),p={}
  for(let k=0;k<fleet.length;k++){
    const mesh=new T.InstancedMesh(bodywork(k),mat,fleet[k].length)
    mesh.name=['Saloon','City taxi','Delivery van','Transit bus'][k]
    mesh.instanceMatrix.setUsage(T.DynamicDrawUsage)
    mesh.frustumCulled=false;mesh.matrixAutoUpdate=false
    meshes.push(mesh);city.add(mesh)
  }
  city.userData.traffic={loops:lines.length,moving,parked:parked.length}
  function updateCity(eye,low){
    const t=(light.u?.uTime?.value??0)/interval,radius=low?565:1290
    const near=!eye||Math.hypot(eye.x-2500,eye.z+3000)<2250+radius&&eye.y<radius+35
    for(let k=0;k<fleet.length;k++){
      const mesh=meshes[k];mesh.visible=near
      if(!near)continue
      let n=0
      for(const car of fleet[k]){
        const v=car.legs?roadPose(car.legs,t+car.offset,p):car
        if(eye&&(v.x-eye.x)**2+(v.y-eye.y)**2+(v.z-eye.z)**2>radius*radius)continue
        obj.position.set(v.x,v.y,v.z)
        obj.rotation.set(v.pitch||0,v.yaw,0,'YXZ')
        obj.updateMatrix()
        mesh.setMatrixAt(n,obj.matrix)
        mesh.setColorAt(n,color.setRGB(...car.tint))
        n++
      }
      mesh.count=n
      mesh.instanceMatrix.needsUpdate=true;mesh.instanceColor.needsUpdate=true
    }
  }
  updateCity()
  return updateCity
}

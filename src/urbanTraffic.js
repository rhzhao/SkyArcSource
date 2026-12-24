import * as T from 'three'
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
  const taxi=type===1,van=type===2,coach=type===8,bus=type===3||coach
  const sport=type===4,pickup=type===5,box=type===6,suv=type===7
  const wagon=type===9,tank=type===10,mini=type===11,truck=box||tank
  const length=[4.36,4.55,5.42,10.43,4.39,5.46,7.81,4.92,9.88,4.73,8.71,3.51][type]
  const w=bus?2.43:truck?2.36:van||pickup?2.1:mini?1.73:1.89
  const roof=coach?4.075:bus?3.12:truck?2.785:van?2.46:sport?1.273:suv||pickup?1.921:mini?1.786:1.56
  const wheel=bus||truck?.477:van||suv||pickup?.396:.346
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
  const belt=bus||truck?1.45:van?1.29:pickup||suv?1.168:sport?.756:.94
  part(0,.19,0,w-.16,.29,length-.55,rubber)
  part(0,.5*(belt+.26),0,w,belt-.26,length,shell,cube,.086,.122)
  const mid=bus?0:truck?length*.5-1.21:pickup?.602:van?-.355:mini?.063:-.189
  const cab=bus?length-.1:truck?2.26:pickup?2.58:van?length-.91:wagon||suv||mini?length*.821:length*.74
  const rake=bus?.094:truck?.352:van||mini||wagon?.574:sport?1.273:1.07
  part(0,(roof+belt)*.5,mid,w-.12,roof-belt,cab,glass,cube,bus?.033:.204,rake)
  part(0,roof+.051,mid,w-(bus?.07:.254),.121,cab-rake+.083,bus?white:shell)
  part(0,.421,length*.5,w-.26,.188,.097,dark)
  part(0,.475,-length*.5,w-.13,.174,.09,silver)
  part(0,.526,length*.5+.051,.54,.115,.043,white)
  if(taxi)part(0,roof+.234,0,.627,.235,.39,head)
  if(sport){
    part(0,roof+.133,mid,1.048,.065,1.384,glass)
    part(0,1.087,-1.957,1.869,.093,.312,dark)
    for(const k of sides)part(k*.534,.899,-1.991,.095,.346,.134,silver)
  }
  if(wagon||suv){
    for(const k of sides)part(k*.674,roof+.193,mid,.083,.181,cab-rake-.186,silver)
    if(wagon)part(0,roof+.435,-.17,.932,.48,2.328,dark,cube,.189,.37)
    else{
      part(0,roof+.126,mid+.32,.834,.037,1.276,glass)
      part(0,roof-.149,-length*.443,1.814,.154,.298,deck)
    }
  }
  if(pickup){
    part(0,belt+.021,-1.612,1.824,.076,1.802,dark)
    for(const k of sides)part(k*.951,belt+.225,-1.616,.172,.52,2.037,shell)
    part(0,belt+.209,-2.568,1.874,.474,.174,deck)
    for(let j=-3;j<=3;j++)part(j*.22,belt+.076,-1.632,.064,.068,1.75,silver)
  }
  if(box){
    part(0,2.385,-1.234,2.344,2.256,5.078,white)
    part(0,2.399,-3.793,2.12,1.915,.094,deck)
    for(const k of sides){
      part(k*1.177,2.184,-1.264,.061,.765,4.864,shell)
      part(k*.485,2.36,-3.86,.085,1.917,.039,silver)
    }
  }
  if(tank){
    const tube=new T.CylinderGeometry(.5,.5,1,14).rotateX(Math.PI/2)
    part(0,2.266,-1.22,2.275,2.114,5.742,silver,tube)
    for(let j=-1;j<=1;j++){
      part(0,2.266,-1.22+1.821*j,2.318,2.166,.177,deck,tube)
      part(0,3.381,-1.22+1.821*j,.744,.132,.565,dark)
    }
  }
  if(mini){
    part(0,belt-.042,-1.711,1.378,.291,.094,white)
    part(0,roof+.13,mid,1.153,.061,1.67,glass)
  }
  if(bus){
    if(coach)part(0,2.734,0,w+.01,.426,length-.025,deck)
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
      for(let j=-4;j<=4;j++)part(k*(w*.5-.058),(roof+belt)*.5,j*1.039,.069,roof-belt,.079,dark)
      part(k*w*.492,1.127,0,.079,.249,length-.42,white)
    }else if(!van&&!truck)part(k*(w*.5-.085),(belt+roof)*.5,mid,.118,roof-belt,.124,dark)
    part(k*w*.489,.369,0,.08,.123,length*.424,dark)
    if(!bus&&!truck)part(k*w*.489,belt-.126,mid-.189,.091,.081,.328,silver)
    if(truck){
      const rear=-length*.195
      part(k*(w*.5-.048),wheel,rear,.28,wheel*2,wheel*2,rubber,tyre)
      part(k*(w*.5+.107),wheel,rear,.041,wheel*1.14,wheel*1.14,silver,tyre)
    }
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

// Treat the open coast road as two lanes joined by a three-metre
// turning circle at either end. Sampling the vertical tangent is important
// where the promenade climbs from the beach to the central plateau.
export function promenadePose(path,distance,p={},lane=3){
  const length=path.length-1,arc=Math.PI*.5,cycle=(length+arc)*2
  const position=(distance%cycle+cycle)%cycle
  const sign=position<length+arc?1:-1,leg=position-(sign<0?length+arc:0)
  const t=sign>0?Math.min(leg,length):Math.max(0,length-leg)
  const i=Math.min(length-1,Math.floor(t)),a=path[i],b=path[i+1],s=t-i
  const dx=(b.x-a.x)*sign,dz=(b.z-a.z)*sign,L=Math.max(.001,Math.hypot(dx,dz))
  const angle=Math.max(0,leg-length)*2
  const cross=lane*Math.cos(angle),ahead=lane*Math.sin(angle)
  p.x=a.x+s*(b.x-a.x)+(dx*ahead-dz*cross)/L
  p.z=a.z+s*(b.z-a.z)+(dz*ahead+dx*cross)/L
  p.y=a.y+s*(b.y-a.y)
  p.yaw=Math.atan2(dx,dz)+angle
  p.pitch=angle>0?0:-Math.atan2((b.y-a.y)*sign,L)
  return p
}
export const vehicleModels=['Saloon','City taxi','Delivery van','Transit bus','Sports coupe','Pickup',
  'Box lorry','Crossover','Double decker','Estate','Milk tanker','City compact']
export function traffic(city,light,routes,parked,random){
  const rand=random(938421),lines=[],fleet=vehicleModels.map(()=>[]),meshes=[]
  for(const {path,width,length,rank,bridge} of routes){
    if(bridge||length<80)continue
    const lane=rank===2?2.44:rank===1?1.91:1.24
    const period=(path.length-1+Math.PI*.5)*2
    const count=Math.floor(length*2/(rank===2?23:rank===1?28:43))
    const speed=(rank===2?14:rank===1?10:6)*(path.length-1)/length
    lines.push(path)
    for(let j=0;j<count;j++){
      let type=Math.floor(rand()*vehicleModels.length)
      if(!rank&&[3,6,8,10].includes(type))type=11
      const tint=type===1?paint[5]:paint[Math.floor(rand()*paint.length)]
      fleet[type].push({path,offset:(j+rand()*.33)*period/count,tint,lane,speed})
    }
  }
  const shore=city.userData.promenade
  const coast=shore?.length>2?140:0
  for(let i=0;i<coast;i++){
    const type=Math.floor(rand()*vehicleModels.length)
    fleet[type].push({coastal:true,offset:(i+rand()*.37)*(shore.length-1+Math.PI*.5)*2/coast,
      tint:type===1?paint[5]:paint[Math.floor(rand()*paint.length)]})
  }
  const moving=fleet.reduce((n,f)=>n+f.length,0)
  for(const car of parked)fleet[car.type].push(car)
  const mat=light.material(vertex,fragment,{}, {side:T.FrontSide})
  const obj=new T.Object3D(),color=new T.Color(),p={}
  for(let k=0;k<fleet.length;k++){
    const mesh=new T.InstancedMesh(bodywork(k),mat,fleet[k].length)
    mesh.name=vehicleModels[k]
    mesh.instanceMatrix.setUsage(T.DynamicDrawUsage)
    mesh.frustumCulled=false;mesh.matrixAutoUpdate=false
    meshes.push(mesh);city.add(mesh)
  }
  city.userData.traffic={loops:lines.length+(coast?1:0),coast,moving,parked:parked.length,types:fleet.map(f=>f.length),models:vehicleModels}
  function updateCity(eye,low){
    const t=(light.u?.uTime?.value??0),radius=low?565:1290
    const near=!eye||(Math.hypot(eye.x-2500,eye.z+3000)<3310+radius||eye.z> -600&&eye.z<6700+radius&&Math.abs(eye.x-2310)<1260+radius)&&eye.y<radius+64
    for(let k=0;k<fleet.length;k++){
      const mesh=meshes[k];mesh.visible=near
      if(!near)continue
      let n=0
      for(const car of fleet[k]){
        let v=car
        if(car.path)v=promenadePose(car.path,t*car.speed+car.offset,p,car.lane)
        else if(car.coastal)v=promenadePose(shore,t*2.34+car.offset,p)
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

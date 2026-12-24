import * as T from 'three'

export const tau=Math.PI*2, sides=[-1,1]
export const white=[.969,.968,.917],ice=[.759,.815,.832],grey=[.371,.44,.475],
  iron=[.116,.156,.182],ink=[.033,.051,.074],navy=[.036,.155,.27],teal=[.035,.613,.606],
  gold=[1,.667,.052],orange=[1,.304,.048],red=[.923,.085,.051],green=[.028,.673,.446],
  glass=[.037,.129,.189,1],signal=[1,.07,.031,2],light=[1,.791,.366,3],wood=[.666,.471,.313],
  canvas=[1,.965,.83,4]

const vertex=`
attribute vec4 paint;
varying vec3 vP,vN,vLocal;
varying vec4 vPaint;
void main(){
  vP=(instanceMatrix*vec4(position,1.)).xyz;
  vN=normalize(mat3(instanceMatrix)*normal);
  vLocal=position;vPaint=paint;
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=`
varying vec3 vP,vN,vLocal;
varying vec4 vPaint;
void main(){
  vec3 p=vP,v=normalize(cameraPosition-p),n=normalize(vN);
  if(dot(n,v)<0.)n=-n;
  float coat=floor(vPaint.w+.5);
  vec3 reflected=reflect(-v,n);
  float diffuse=max(0.,dot(n,uSun));
  float edge=pow5(1.-sat(dot(v,n)));
  float tide=.698+.302*smoothstep(-.5,2.17,p.y);
  float grain=noise(vec2(vLocal.x+vLocal.y,vLocal.z)*.052);
  vec3 fill=vec3(.548,.612,.699)*(.946+.201*n.y)+uWarm*diffuse*.618;
  float spec=pow(sat(dot(reflected,uSun)),68.);
  vec3 c=vPaint.rgb*fill*(tide*(.956+.068*grain));
  c+=.091*uRadiance*spec;
  if(coat==1.){
    c+=atmosphere(reflected)*(.135+.501*edge)+uRadiance*.88*spec;
  }else if(coat==2.){
    float flash=smoothstep(.68,.945,cos(uTime*3.41));
    c=vPaint.rgb*(.596+1.35*flash)+vec3(.48,.276,.088)*flash;
  }else if(coat==3.){
    c=mix(c,vPaint.rgb*1.14,.93-.56*uSun.y);
  }else if(coat==4.){
    c+=uWarm*.27*max(.0,-dot(n,uSun));
  }else if(coat==5.){
    float u=vLocal.z*2.42;
    float rib=1.-smoothstep(.118,.22+fwidth(u),abs(fract(u)-.5));
    c*=1.-.216*rib*(1.-smoothstep(.07,.64,fwidth(u)))*abs(n.x+n.z);
  }
  gl_FragColor=vec4(air(c*(1.-planeShadow(p)),p),1.);
}`
export function marineMaterial(lighting){return lighting.material(vertex,fragment)}

const unit=new T.BoxGeometry()
const tube=new T.CylinderGeometry(1,1,1,12)
const ball=new T.SphereGeometry(1,12,8)
const ring=new T.TorusGeometry(1,.079,6,20)
const axis=new T.Vector3(0,1,0)
const round=new T.CylinderGeometry(1,1,1,8,1,true)
const circles=new Map()

const p=new T.Vector3(),q=new T.Vector3(),r=new T.Vector3()
const position=new T.Matrix4(),rotation=new T.Quaternion(),normal=new T.Matrix3()
const euler=new T.Euler()

// Merge a single prototype for each type of vessel, mark, tower and rotor.
// Their transforms are updated through the instance buffer, in metres.
export class Forge{
  pos=[];norm=[];paint=[];index=[]
  add(shape,c,x,y,z,w,h,d,rx=0,ry=0,rz=0){
    position.compose(p.set(x,y,z),rotation.setFromEuler(euler.set(rx,ry,rz,'YXZ')),q.set(w,h,d))
    this.append(shape,c)
  }
  append(shape,c){
    const start=this.pos.length/3
    normal.getNormalMatrix(position)
    const a=shape.attributes
    for(let i=0;i<a.position.count;i++){
      p.fromBufferAttribute(a.position,i).applyMatrix4(position)
      q.fromBufferAttribute(a.normal,i).applyNormalMatrix(normal)
      this.pos.push(p.x,p.y,p.z);this.norm.push(q.x,q.y,q.z)
      this.paint.push(c[0],c[1],c[2],c[3]||0)
    }
    for(const i of shape.index.array)this.index.push(start+i)
  }
  face(c,a,b,d,e){
    const start=this.pos.length/3
    p.fromArray(a)
    q.fromArray(b).sub(p).cross(r.fromArray(d).sub(p)).normalize()
    for(const v of e?[a,b,d,e]:[a,b,d]){
      this.pos.push(...v);this.norm.push(q.x,q.y,q.z)
      this.paint.push(c[0],c[1],c[2],c[3]||0)
    }
    this.index.push(start,start+1,start+2)
    if(e)this.index.push(start,start+2,start+3)
  }
  box(...args){this.add(unit,...args)}
  pipe(c,x,y,z,r,h,rx=0,rz=0){this.add(tube,c,x,y,z,r,h,r,rx,0,rz)}
  ball(c,x,y,z,w,h=w,d=w){this.add(ball,c,x,y,z,w,h,d)}
  hoop(c,x,y,z,r,a=Math.PI/2){this.add(ring,c,x,y,z,r,r,r,a)}
  rod(c,a,b,w,d=w){
    p.fromArray(a);q.fromArray(b).sub(p)
    const length=q.length()
    p.addScaledVector(q,.5)
    position.compose(p,rotation.setFromUnitVectors(axis,q.normalize()),r.set(w,length,d))
    this.append(unit,c)
  }
  // Open-ended pipe sections meet under the adjoining fittings. A single
  // normal transform handles railings, shrouds and inclined deck machinery.
  tube(c,a,b,radius){
    p.fromArray(a);q.fromArray(b).sub(p)
    const length=q.length()
    if(length<.00001)return
    p.addScaledVector(q,.5)
    position.compose(p,rotation.setFromUnitVectors(axis,q.normalize()),r.set(radius,length,radius))
    this.append(round,c)
  }
  wire(c,a,b,radius,sag=.17,steps=6){
    let prev=a
    for(let i=1;i<=steps;i++){
      const t=i/steps,pt=a.map((v,k)=>v+(b[k]-v)*t)
      pt[1]-=sag*4*t*(1-t)
      this.tube(c,prev,pt,radius)
      prev=pt
    }
  }
  torus(c,x,y,z,radius,section,rx=0,ry=0){
    const k=section/radius
    if(!circles.has(k))circles.set(k,new T.TorusGeometry(1,k,8,24))
    this.add(circles.get(k),c,x,y,z,radius,radius,radius,rx,ry)
  }
  rail(c,a,b,h=1.18,pitch=2.2,radius=.047){
    const n=Math.ceil(Math.hypot(a[0]-b[0],a[2]-b[2])/pitch)
    if(!n)return
    for(let i=0;i<=n;i++){
      const t=i/n,x=a[0]+(b[0]-a[0])*t,y=a[1]+(b[1]-a[1])*t,z=a[2]+(b[2]-a[2])*t
      this.tube(c,[x,y,z],[x,y+h,z],radius)
    }
    for(const k of [.36,.68,1]){
      this.tube(c,[a[0],a[1]+k*h,a[2]],[b[0],b[1]+k*h,b[2]],k===1?radius:radius*.66)
    }
  }
  ladder(c,x,y,z,h,w,spacing=.36){
    for(const s of sides)this.pipe(c,x+s*w/2,y+h/2,z,.054,h)
    for(let j=spacing/2;j<h;j+=spacing)this.tube(c,[x-w/2,y+j,z],[x+w/2,y+j,z],.042)
  }
  cone(c,y0,r0,y1,r1,n=18){
    const g=new T.CylinderGeometry(r1,r0,y1-y0,n)
    this.add(g,c,0,(y0+y1)/2,0,1,1,1)
  }
  geometry(){
    const g=new T.BufferGeometry()
    for(const [k,a,n] of [['position',this.pos,3],['normal',this.norm,3],['paint',this.paint,4]])
      g.setAttribute(k,new T.Float32BufferAttribute(a,n))
    g.setIndex(this.index)
    return g
  }
}

export function instances(scene,geometry,mat,n,name){
  const m=new T.InstancedMesh(geometry,mat,n)
  m.name=name
  m.frustumCulled=false
  m.matrixAutoUpdate=false
  m.instanceMatrix.setUsage(T.DynamicDrawUsage)
  scene.add(m);return m
}
export function visible(mesh,count){
  mesh.visible=!!count;mesh.count=count
  if(count)mesh.instanceMatrix.needsUpdate=true
}

import {installFixtures} from './quayDetails.js'
import * as T from 'three'
import {Batch} from './landmarks.js'

// Local axes for each house, boat or pier. All generated coordinates end up
// in world space, with two draw calls per level of detail for the whole port.
export const tau=Math.PI*2, sides=[-1,1]
export const chalk=[.98,.953,.836], ink=[.058,.091,.109], iron=[.21,.26,.28],
  wood=[.55,.364,.226], tar=[.237,.16,.123], brass=[.95,.66,.26],
  red=[.89,.146,.081], glass=[.046,.135,.177], lamp=[1,.738,.31]
export const timber=1,slate=2,stone=3,windowGlass=4,luminous=5,beacon=6,deck=7

const vertex=`
attribute float finish;
varying vec3 vP,vC,vLocal;
varying float vFinish;
#ifndef USE_INSTANCING
 attribute vec3 paint;
#endif
void main(){
  #ifdef USE_INSTANCING
    vP=(instanceMatrix*vec4(position,1.)).xyz;
    vC=instanceColor;
    vec3 size=vec3(length(instanceMatrix[0].xyz),length(instanceMatrix[1].xyz),length(instanceMatrix[2].xyz));
    vLocal=vec3(finish==7.?position.z*size.z:dot(position.xz*size.xz,vec2(1.)),position.y*size.y,position.y);
  #else
    vP=position; vC=paint;
    vLocal=vec3(position.x+position.z,position.y,0.);
  #endif
  vFinish=finish;
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=`
varying vec3 vP,vC,vLocal;
varying float vFinish;
float joint(float x){
  float f=fwidth(x);
  return (1.-smoothstep(.035,.075+f,abs(fract(x+.5)-.5)))*(1.-smoothstep(.13,.69,f));
}
void main(){
  vec3 p=vP,n=normalize(cross(dFdx(p),dFdy(p)));
  vec3 view=normalize(cameraPosition-p),r=reflect(-view,n);
  float coat=floor(vFinish+.5);
  vec2 uv=vLocal.xy;
  float grain=noise(.042*vec2(p.x+p.y,p.z-p.y*.62));
  float ao=.955+.117*(grain-.5);
  if(coat==1.){
    ao*=1.-.234*joint(uv.x*3.13);
    ao*=1.-.246*smoothstep(.27,.5,abs(vLocal.z));
    ao*=.941+.115*noise(vec2(uv.x*.135,uv.y*.012));
  }else if(coat==2.){
    float course=uv.x*2.25;
    ao*=1.-.22*joint(course);
    ao*=.855+.256*noise(floor(p.xz*1.93)*.015);
  }else if(coat==3.){
    float row=uv.y*1.8;
    ao*=.91+.19*noise(floor(uv*1.8)*.029);
    ao*=1.-.22*max(joint(row),joint(uv.x*1.24+.5*floor(row)));
  }else if(coat==7.){
    ao*=.935+.12*noise(vec2(uv.x*.063,uv.y*.018))-.237*joint(uv.x*2.61);
  }
  ao*=.73+.27*smoothstep(-.25,2.3,p.y);
  float diffuse=max(0.,dot(n,uSun));
  vec3 sky=vec3(.525,.576,.649)*(.97+.21*n.y);
  vec3 col=vC*(sky+uWarm*diffuse*.605)*ao;
  if(coat==4.){
    float k=pow5(1.-sat(dot(view,n)));
    col+=atmosphere(r)*(.137+.485*k)+uRadiance*pow(sat(dot(r,uSun)),59.);
  }
  col*=1.-planeShadow(p);
  if(coat==5.)col=mix(col,vC*1.3,.62+.38*(1.-uSun.y));
  if(coat==6.){
    float axis=uTime*.972;
    float glow=pow(abs(dot(normalize(view.xz),vec2(sin(axis),cos(axis)))),32.);
    col=vC*(.88+.46*glow)+vec3(.86,.65,.45)*glow;
  }
  gl_FragColor=vec4(air(col,p),1.);
}`

// Drape the soft contact shadows over densely sampled terrain.
// On the water the second layer follows the ocean plane at zero elevation.
class Contacts{
  constructor(ground,water){
    this.ground=ground;this.water=water;this.xyz=[];this.uv=[];this.index=[]
  }
  add(frame,x,z,w,d,opacity,sea){
    const {xyz,uv,index}=this,base=xyz.length/3
    const nx=sea?1:Math.ceil(w/2),nz=sea?1:Math.ceil(d/2)
    for(let j=0;j<=nz;j++)for(let i=0;i<=nx;i++){
      const u=i/nx-.5,v=j/nz-.5
      const [a,,b]=frame.at(x+w*u,0,z+d*v)
      xyz.push(a,sea?this.water+.055:this.ground(a,b)+.15,b)
      uv.push(u*2,v*2,opacity)
      if(i&&j){
        const k=base+i+j*(nx+1)
        index.push(k-nx-2,k-1,k-nx-1,k-1,k,k-nx-1)
      }
    }
  }
  draw(group,light){
    if(!this.index.length)return
    const g=new T.BufferGeometry()
    g.setAttribute('position',new T.Float32BufferAttribute(this.xyz,3))
    g.setAttribute('falloff',new T.Float32BufferAttribute(this.uv,3))
    g.setIndex(this.index)
    const m=light.material(`
      attribute vec3 falloff;
      varying vec3 vFall;
      void main(){
        vFall=falloff;
        gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);
      }`,`
      varying vec3 vFall;
      void main(){
        vec2 f=abs(vFall.xy);
        gl_FragColor=vec4(.012,.039,.062,vFall.z*(1.-smoothstep(.33,1.,max(f.x,f.y))));
      }`,{},{transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-2})
    group.add(new T.Mesh(g,m))
  }
}

class Layer{
  boxes=new Batch()
  finishes=[];xyz=[];paint=[];finish=[];index=[]
  face(points,c,f){
    const start=this.xyz.length/3
    for(const p of points){this.xyz.push(...p);this.paint.push(...c);this.finish.push(f)}
    for(let i=2;i<points.length;i++)this.index.push(start,start+i-1,start+i)
  }
  draw(parent,mat){
    let boxes
    if(this.finishes.length){
      const g=new T.BoxGeometry()
      // Put structural elements first so distant views can use the same
      // instance buffer and simply stop before fittings and small lights.
      const parts=this.boxes.parts,large=[],small=[]
      for(let i=0;i<parts.length;i++){
        const [,,,w,h,d]=parts[i]
        const list=Math.max(w,h,d)>3.94?large:small
        list.push(i)
      }
      const order=large.concat(small)
      this.boxes.parts=order.map(i=>parts[i])
      g.setAttribute('finish',new T.InstancedBufferAttribute(new Float32Array(order.map(i=>this.finishes[i])),1))
      boxes=this.boxes.draw(parent,mat,g)
      boxes.userData.structural=large.length
    }
    if(this.index.length){
      const g=new T.BufferGeometry()
      g.setAttribute('position',new T.Float32BufferAttribute(this.xyz,3))
      g.setAttribute('paint',new T.Float32BufferAttribute(this.paint,3))
      g.setAttribute('finish',new T.Float32BufferAttribute(this.finish,1))
      g.setIndex(this.index)
      groupMesh(parent,g,mat)
    }
    return boxes
  }
}
function groupMesh(parent,g,mat){
  g.computeBoundingSphere()
  const mesh=new T.Mesh(g,mat)
  mesh.matrixAutoUpdate=false;parent.add(mesh)
}

class Frame{
  constructor(kit,x,y,z,a=0,s=1){
    this.kit=kit;this.x=x;this.y=y;this.z=z;this.a=a;this.s=s
    this.cos=Math.cos(a)*s;this.sin=Math.sin(a)*s;this.layer=kit.main
  }
  at(x,y,z){
    return [this.x+x*this.cos+z*this.sin,this.y+y*this.s,this.z+z*this.cos-x*this.sin]
  }
  detail(close=true){this.layer=close?this.kit.close:this.kit.main}
  box(x,y,z,w,h,d,c,f=0,a=0,roll=0){
    this.layer.boxes.box(...this.at(x,y,z),w*this.s,h*this.s,d*this.s,c,this.a+a,roll)
    this.layer.finishes.push(f)
  }
  beam(a,b,size,c,depth=size){
    const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2]
    this.box(a[0]+x/2,a[1]+y/2,a[2]+z/2,Math.hypot(x,y,z),size,depth,c,0,
      Math.atan2(-z,x),Math.atan2(y,Math.hypot(x,z)))
  }
  face(p,c,f=0){this.layer.face(p.map(q=>this.at(...q)),c,f)}
  // A stack of frusta. Radius zero on either end closes the profile.
  ring(x,z,y,r,top,rt,c,segments=18,f=0){
    const pt=(i,h,w)=>[x+Math.sin(i*tau/segments)*w,h,z+Math.cos(i*tau/segments)*w]
    for(let i=0;i<segments;i++){
      const v=[pt(i,y,r)]
      if(r)v.push(pt(i+1,y,r))
      v.push(pt(i+1,top,rt))
      if(rt)v.push(pt(i,top,rt))
      this.face(v,c,f)
    }
  }
  prop(name,x,y,z,a=0,w=1,h=w,d=w){
    const layout=this.kit.layout
    if(!layout.has(name))layout.set(name,[])
    layout.get(name).push([...this.at(x,y,z),this.a+a,this.s*w,this.s*h,this.s*d])
  }
  shadow(x,z,w,d,amount=.55,sea=false){this.kit.contacts.add(this,x,z,w,d,amount,sea)}
}
export class QuayKit{
  main=new Layer();close=new Layer()
  layout=new Map()
  constructor(ground,water=0){this.contacts=new Contacts(ground,water)}
  frame(...args){return new Frame(this,...args)}
  build(group,detail,light){
    const mat=light.material(vertex,fragment)
    const boxes=this.main.draw(group,mat)
    this.close.draw(detail,mat)
    this.contacts.draw(detail,light)
    this.updateFixtures=installFixtures(detail,light,this.layout)
    // Movable landmarks retain their frame. Release authoring arrays after upload.
    for(const layer of [this.main,this.close]){
      layer.finishes.length=layer.xyz.length=layer.paint.length=layer.finish.length=layer.index.length=0
    }
    this.contacts.xyz.length=this.contacts.uv.length=this.contacts.index.length=0
    this.layout.clear()
    return boxes
  }
}

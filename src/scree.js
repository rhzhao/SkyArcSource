import * as T from 'three'
import {waterLevel} from './ground.js'

// 5 x 5 cells on the full preset, 3 x 3 on low. A direct-mapped ring holds
// at most one tile for each (i mod 5, j mod 5). Refill only entering cells.
// The maximum visible distance stays inside the loaded ring at cell edges.
const pitch=288,clusters=17,group=6,capacity=clusters*group
// Eroded plates. The waist recesses beneath a short, overhanging bed,
// with an irregular bevel on the crown. Vertex offsets are per instance.
const strides=[1.12,.92,1.07,.86,.97,1.16,.93,.82]
const beds=[[-1.43,1.08],[.21,1.01],[.29,.85],[.37,.97],[.71,.91],[1,.67]]
function stone(){
  const g=new T.BufferGeometry(),p=[],indices=[],sides=strides.length
  for(let layer=0;layer<beds.length;layer++)for(let k=0;k<sides;k++){
    const [h,r]=beds[layer]
    const a=k*2*Math.PI/sides+.12*h,s=strides[k]*r
    p.push(Math.sin(a)*s,h-(k%3)*.071,Math.cos(a)*s*.53)
    if(layer<beds.length-1){
      const i=layer*sides+k,j=layer*sides+(k+1)%sides
      indices.push(i,j,i+sides,i+sides,j,j+sides)
    }
  }
  const last=(beds.length-1)*sides
  for(let k=1;k<sides-1;k++)indices.push(last,last+k,last+k+1)
  g.setAttribute('position',new T.Float32BufferAttribute(p,3))
  g.setIndex(indices)
  return g
}
const vs=`
attribute vec4 site,shape;
uniform float uLow;
varying vec3 vP;
varying vec3 vMix;
void main(){
  vec3 p=position;
  float seed=fract(shape.w*219.149);
  float side=dot(p.xz,vec2(1.6,3.1));
  float breakage=sin(seed*27.+side*4.);
  p.xz*=1.+.152*breakage;
  p.y+=.079*breakage+.18*(seed-.5)*side;
  p.y*=shape.x;
  p.z=p.z*(.72+.62*seed)+p.y*.26;
  p.x*=.84+shape.w*.88;
  p.y+=p.z*.33+p.x*.14;
  float a=shape.y-1.5707963;
  p.xz=mat2(cos(a),sin(a),-sin(a),cos(a))*p.xz;
  float d=length(site.xyz-cameraPosition);
  float limit=mix(542.,250.,uLow);
  float fade=1.-smoothstep(limit*.69,limit,d);
  p.y-=1.92*(1.-fade);
  vP=site.xyz+site.w*p;
  vMix=vec3(shape.z,shape.w,position.y);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
  if(fade==0.)gl_Position=vec4(2.,2.,2.,1.);
}
`
const fs=`
varying vec3 vP,vMix;
void main(){
  vec3 n=normalize(cross(dFdx(vP),dFdy(vP)));
  vec2 uv=vec2(vP.x*.66+vP.z,vP.y+vP.z*.19-vP.x*.13);
  vec4 a=texture2D(uNoise,uv*vec2(.027,.075));
  vec4 b=texture2D(uNoise,uv*vec2(.004,.043)+a.gr*.035);
  vec3 rock=mix(vec3(.24,.268,.286),vec3(.597,.558,.479),vMix.y*.52+b.g*.48);
  float strata=texture2D(uNoise,uv*vec2(.0028,.031)+.049*a.rg).g;
  float cracks=smoothstep(.50,.72,b.g*.35+strata*.65);
  float joint=1.-smoothstep(.013,.112,abs(vMix.z-.219));
  float quartz=1.-smoothstep(.013,.086,abs(vMix.z-.43+.07*a.r));
  rock*=.79+.43*b.r+.41*(a.g-.46)-.32*cracks+.19*(a.a-.5)-.22*joint;
  rock+=vec3(.168,.151,.136)*quartz;
  float ice=smoothstep(1180.,1650.,vP.y+170.*a.r)*smoothstep(.42,.79,n.y+.21*(a.r-.5));
  rock=mix(rock,vec3(.84,.89,.95),ice);
  vec3 moss=mix(vec3(.072,.15,.09),vec3(.28,.37,.155),vMix.y)*(.61+.78*a.r);
  float lichen=smoothstep(.49,.73,b.r+.14*n.y)*(1.-smoothstep(605.,970.,vP.y));
  float turf=vMix.x*smoothstep(.46,.73,.53*n.y+.47*a.r);
  vec3 base=mix(rock,moss,max(turf,lichen*.66));
  float occlusion=.69+.31*smoothstep(-.14,.85,vMix.z);
  n=normalize(n+vec3(a.rg-.5,strata-.5)*.74);
  vec3 direct=uWarm*max(0.,dot(n,uSun))*.57*(1.-.44*shade(vP));
  vec3 c=base*(vec3(.449,.538,.63)*(.974+.19*n.y)+direct)*occlusion;
  gl_FragColor=vec4(air(c*(1.-planeShadow(vP)),vP),1.);
}`

export class Scree{
  cells=[]
  constructor(scene,light,ground,random){
    this.ground=ground;this.random=random
    const base=stone(),mat=light.material(vs,fs)
    for(let i=0;i<25;i++){
      const g=new T.InstancedBufferGeometry()
      g.index=base.index;g.attributes={...base.attributes}
      for(const key of ['site','shape'])g.setAttribute(key,new T.InstancedBufferAttribute(new Float32Array(capacity*4),4).setUsage(T.DynamicDrawUsage))
      g.boundingSphere=new T.Sphere()
      g.instanceCount=0
      const mesh=new T.Mesh(g,mat)
      mesh.visible=false;mesh.matrixAutoUpdate=false
      scene.add(mesh)
      this.cells.push({mesh})
    }
  }
  fill(cell,ix,iz){
    const {ground}=this,g=cell.mesh.geometry,{site,shape}=g.attributes
    const rng=this.random(Math.imul(ix,73856093)^Math.imul(iz,19349663)^94817)
    let n=0,min=Infinity,max=-Infinity
    for(let i=0;i<clusters;i++){
      const x=(ix+rng())*pitch,z=(iz+rng())*pitch
      const y=ground(x,z)
      // Wave-worn shingle and basalt take over below the beach berm.
      if(y<Math.max(17,waterLevel(x,z)+2)||x>760&&x<1580&&z>4170&&z<8260||
        Math.hypot((x-2530)/1600,(z+3000)/2420)<.86)continue
      const dx=ground(x+9,z)-ground(x-9,z),dz=ground(x,z+9)-ground(x,z-9)
      const slope=Math.hypot(dx,dz)/18
      const mossy=slope<.52&&y>16&&y<776
      const angle=Math.atan2(-dz,dx)
      const radius=mossy?1.24+rng()*2.6:1.4+Math.min(1.2,slope)*5.3+rng()*2.3
      const tint=.24+rng()*.56
      for(let j=0;j<group;j++){
        const size=radius*(1-j*.139)
        const offset=radius*(j%2?1:-1)*j*.38
        const u=x+Math.sin(angle)*offset+(rng()-.5)*size*.73
        const v=z+Math.cos(angle)*offset+(rng()-.5)*size*.73
        const h=ground(u,v)
        if(h<Math.max(14,waterLevel(u,v)+2))continue
        const height=mossy?.46+rng()*.31:.29+rng()*.51
        site.setXYZW(n,u,h-size*.21,v,size)
        shape.setXYZW(n,height,-angle+rng()*.39-.195,mossy?1:0,tint+rng()*.18)
        min=Math.min(min,h-size*1.6);max=Math.max(max,h+size)
        n++
      }
    }
    cell.ix=ix;cell.iz=iz
    g.instanceCount=cell.total=n
    if(!n)return
    site.needsUpdate=shape.needsUpdate=true
    g.boundingSphere.center.set((ix+.5)*pitch,(min+max)*.5,(iz+.5)*pitch)
    g.boundingSphere.radius=Math.hypot(pitch*.708+92,(max-min)*.5)
  }
  update(eye,low){
    if(eye.y>4400){
      if(this.range!==0)for(const cell of this.cells)cell.mesh.visible=false
      this.range=0
      return
    }
    const ix=Math.floor(eye.x/pitch),iz=Math.floor(eye.z/pitch),range=low?1:2
    if(this.ix!==ix||this.iz!==iz||this.range!==range){
      this.ix=ix;this.iz=iz;this.range=range
      for(const cell of this.cells)cell.active=false
      for(let i=ix-range;i<=ix+range;i++)for(let j=iz-range;j<=iz+range;j++){
        const cell=this.cells[((i%5+5)%5)*5+(j%5+5)%5]
        if(cell.ix!==i||cell.iz!==j)this.fill(cell,i,j)
        cell.active=cell.total>0
        cell.mesh.geometry.instanceCount=low?Math.ceil(cell.total*.53):cell.total
      }
    }
    for(const {active,mesh} of this.cells){
      const b=mesh.geometry.boundingSphere
      mesh.visible=!!active&&b.center.distanceToSquared(eye)<((low?250:542)+b.radius)**2
    }
  }
}

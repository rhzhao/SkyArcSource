import * as T from 'three'
import {waterLevel} from './ground.js'

// 5 x 5 cells on the full preset, 3 x 3 on low. A direct-mapped ring holds
// at most one tile for each (i mod 5, j mod 5). Refill only entering cells.
// The maximum visible distance stays inside the loaded ring at cell edges.
const pitch=288,clusters=17,group=6,capacity=clusters*group
// Each formation is lofted in local coordinates. A common topology lets
// six different solid meshes share the same batch and three index lists.
// The bottom ring stays below contact, with an open underside in bedrock.
const forms=['position','tableRock','finRock','bedsRock','torRock','splitRock']
const signedPow=(v,n)=>Math.sign(v)*Math.pow(Math.abs(v),n)
const gauss=x=>Math.exp(-x*x)
function carve(type,t,a,rounded){
  const cs=Math.cos(a),sn=Math.sin(a)
  const chip=.044*Math.cos(11*a+4*t)+.027*Math.sin(17*a-6*t)+.019*Math.sin(7*a+47*t)
  // A notch preferentially follows one fracture rather than wrapping
  // uniformly round the stone. Wave-worn cobbles have shallower grooves.
  const cut=gauss((t-.26-.063*cs+.042*sn)*18)*(.34+.66*Math.abs(cs))
  let x=sn,z=cs,y=t,w=1,lean=0,bend=0
  switch(type){
    case 0:{ // Polygonal column with prismatic fluting and a broken rim.
      const sector=Math.PI/3,d=a-sector*Math.round(a/sector)
      w=.89/Math.cos(d)-.19*t-.12*cut-.17*gauss((1-t)*12)+chip
      w-=.12*gauss(Math.sin(3*a)*6)*Math.sin(1.7+t)
      y*=1+.095*cs-.071*sn+.046*Math.cos(4*a)
      lean=.14*t
      break
    }
    case 1: // Undercut table with a resistant cap and asymmetric foot.
      x=signedPow(sn,.63);z=signedPow(cs,.72)
      w=.93+.12*Math.cos(7.74*t)-.21*gauss((t-.55)*7)-.32*gauss((1-t)*10)
      w+=chip+.093*sn-.14*cut
      y*=.87+.086*sn-.042*cs
      bend=-.18*t
      break
    case 2: // Knife-edge slabs of tilted schist.
      x=signedPow(sn,.71);z*=.69
      w=1.12-.41*t-.16*t*t+chip-.16*cut
      y*=.94+.33*sn+.17*Math.cos(3*a)
      lean=.36*t;bend=.19*t
      break
    case 3:{ // Stacked, flaking sandstone with three distinct ledges.
      const strata=t+.044*sn-.055*cs
      x=signedPow(sn,.73);z=signedPow(cs,.74)
      w=.98+.093*Math.sin(strata*21)-.22*gauss((strata-.38)*19)
        -.17*gauss((strata-.64)*22)-.19*t-.22*gauss((1-t)*12)+chip
      y*=.79+.083*cs
      lean=-.21*t
      break
    }
    case 4: // Domed glacial erratic, polished along its long axis.
      w=1.06*Math.sqrt(1-.89*t*t)+.09*sn+.04*Math.sin(4*a)+chip*.5
      y*=.74+.095*sn-.048*cs
      bend=.23*t
      break
    default:{ // A deep joint divides the crown of the chalk buttress.
      x=signedPow(sn,.57);z=signedPow(cs,.76)
      const rift=gauss((sn+.11*cs)*4.6)
      w=.99-.22*t-.13*cut-.18*gauss((1-t)*11)-.24*rift+chip
      y*=1+.13*sn-.41*rift*t+.076*cs
      lean=-.12*t
    }
  }
  if(rounded){
    w=.36*w+.68*Math.sqrt(1-.93*t*t)
    x=.64*sn+.36*x;z=.66*cs+.34*z
    lean*=.46;bend*=.56
    y*=type===2?.54:.8
  }
  return [x*w+lean,y,z*w+bend]
}
export function formations(kind){
  const small=kind==='shingle',talus=kind==='scree'
  const sides=small?16:talus?24:30,rings=small?12:talus?20:19
  const attributes={}
  for(let type=0;type<forms.length;type++){
    const p=[]
    for(let j=0;j<rings;j++)for(let k=0;k<sides;k++){
      const a=2*Math.PI*k/sides,t=Math.max(0,(j-1)/(rings-2))
      const [x,y,z]=carve(type,t,a,small)
      p.push(x,j===0?-1:y,z)
    }
    const top=[1.04,.89,1.12,.825,.791,.685][type]
    p.push([.14,0,.36,-.21,0,-.12][type]*(small?.46:1),
           small?top*(type===2?.54:.8):top,[0,-.18,.19,0,.23,0][type]*(small?.56:1))
    attributes[forms[type]]=new T.Float32BufferAttribute(p,3)
  }
  function stitch(rows,step){
    const indices=[]
    for(let i=1;i<rows.length;i++)for(let k=0;k<sides;k+=step){
      const n=rows[i-1]*sides+k,m=rows[i-1]*sides+(k+step)%sides
      const d=(rows[i]-rows[i-1])*sides
      indices.push(n,m,n+d,n+d,m,m+d)
    }
    const last=sides*(rings-1)
    for(let k=0;k<sides;k+=step)indices.push(last+k,last+(k+step)%sides,sides*rings)
    return new T.Uint16BufferAttribute(indices,1)
  }
  return {attributes,variants:forms.length,
    fine:stitch(Array.from({length:rings},(_,i)=>i),1),
    medium:stitch(small?[0,1,5,9,11]:[0,1,4,7,10,13,16,rings-1],small?2:3),
    coarse:stitch(small?[0,6,11]:[0,1,10,rings-1],small?4:talus?4:5)}
}

// Geological belts extend across cluster boundaries. The small modifier
// breaks up repeats within a belt but adjacent columns remain related.
export function facies(x,z,tint){
  const wave=.40*Math.sin(.0082*x+.0047*z)+.26*Math.sin(.013*z-.0023*x)
  return Math.max(0,Math.min(5,Math.floor(3+4.6*wave+2.84*(tint-.5))))
}
export const selectedRock=`
attribute vec3 tableRock,finRock,bedsRock,torRock,splitRock;
uniform vec4 uCloseRock;
vec3 formation(float style){
  if(style<1.5)return style<.5?position:tableRock;
  if(style<3.5)return style<2.5?finRock:bedsRock;
  return style<4.5?torRock:splitRock;
}
`

// One reusable high-resolution batch per habitat. Only the nearby
// instances are copied, and only after the eye has moved 12 metres.
// Main and mirror passes both use the same world-space selection sphere.
export class CloseRocks{
  center={value:new T.Vector4(0,0,0,0)}
  constructor(scene,light,base,vertex,fragment,key,radius,small){
    this.radius=radius;this.key=key;this.small=small
    const g=new T.InstancedBufferGeometry()
    g.index=base.fine;g.attributes={...base.attributes}
    for(const name of ['site',key])g.setAttribute(name,
      new T.InstancedBufferAttribute(new Float32Array(1024*4),4).setUsage(T.DynamicDrawUsage))
    g.instanceCount=0
    const mat=light.material(vertex,fragment,{uCloseRock:{value:new T.Vector4(0,0,0,0)}})
    if(small)mat.defines={SHINGLE:1}
    const mesh=this.mesh=new T.Mesh(g,mat)
    mesh.name='Near '+(small?'shingle':key==='shape'?'talus':'sea stacks')
    mesh.visible=false;mesh.matrixAutoUpdate=false;mesh.frustumCulled=false
    scene.add(mesh)
  }
  update(eye,low,cells){
    const {center:{value:c},mesh,key,radius}=this
    const g=mesh.geometry
    if(low){
      c.w=0;mesh.visible=false;g.instanceCount=0
      return
    }
    if(c.w>0&&(eye.x-c.x)**2+(eye.y-c.y)**2+(eye.z-c.z)**2<144)return
    c.set(Math.fround(eye.x),Math.fround(eye.y),Math.fround(eye.z),radius)
    const out=g.attributes.site,shape=g.attributes[key]
    let n=0
    for(const cell of cells){
      if(!cell.mesh.visible||cell.small!==this.small)continue
      const src=cell.mesh.geometry,b=src.boundingSphere
      if(b.center.distanceToSquared(eye)>(radius+b.radius)**2)continue
      const a=src.attributes.site,other=src.attributes[key]
      for(let i=0;i<src.instanceCount;i++){
        const x=a.getX(i),y=a.getY(i),z=a.getZ(i)
        if((x-c.x)**2+(y-c.y)**2+(z-c.z)**2>=radius*radius)continue
        if(n===out.count){
          // A future denser data set must never create a missing rock.
          c.w=0;g.instanceCount=0;mesh.visible=false
          return
        }
        out.setXYZW(n,x,y,z,a.getW(i))
        shape.setXYZW(n,other.getX(i),other.getY(i),other.getZ(i),other.getW(i))
        n++
      }
    }
    g.instanceCount=n;mesh.visible=n>0
    if(n)out.needsUpdate=shape.needsUpdate=true
  }
}
const vs=selectedRock+`
attribute vec4 site,shape;
uniform float uLow;
varying vec3 vP;
varying vec3 vMix;
varying float vStyle;
void main(){
  vStyle=floor(shape.w);
  float tint=fract(shape.w);
  vec3 p=formation(vStyle);
  float layer=p.y;
  float seed=fract(tint*219.149);
  float side=dot(p.xz,vec2(1.6,3.1));
  float breakage=sin(seed*27.+side*4.);
  p.xz*=1.+.084*breakage;
  p.y+=.051*breakage+.092*(seed-.5)*side;
  p.y*=shape.x;
  p.z=p.z*(.42+.24*seed)+p.y*.13;
  p.x*=.84+tint*.88;
  p.y+=p.z*.33+p.x*.14;
  float a=shape.y-1.5707963;
  p.xz=mat2(cos(a),sin(a),-sin(a),cos(a))*p.xz;
  float d=length(site.xyz-cameraPosition);
  float limit=mix(542.,250.,uLow);
  float fade=1.-smoothstep(limit*.69,limit,d);
  p.y-=1.92*(1.-fade);
  vP=site.xyz+site.w*p;
  vMix=vec3(shape.z,tint,layer);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
  if(fade==0.||distance(uCloseRock.xyz,site.xyz)<uCloseRock.w)gl_Position=vec4(2.,2.,2.,1.);
}
`
const fs=`
varying vec3 vP,vMix;
varying float vStyle;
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
  float leach=smoothstep(.32,.76,strata+.12*a.g);
  if(vStyle<.5)rock*=vec3(.68,.73,.79);
  else if(vStyle<1.5)rock=mix(rock,vec3(.61,.448,.292),.38*leach);
  else if(vStyle<2.5)rock*=vec3(.75,.83,.962);
  else if(vStyle<3.5)rock*=vec3(1.17,.938,.79)*(.93+.16*sin(19.*vMix.z));
  else if(vStyle<4.5)rock+=.073*(a.b-.23);
  else rock=mix(rock,vec3(.708,.668,.563),.49*leach);
  float mica=smoothstep(.72,.82,.64*a.b+.36*b.a);
  rock+=vec3(.149,.141,.119)*mica;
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
    const base=this.base=formations('scree')
    this.close=new CloseRocks(scene,light,base,vs,fs,'shape',136)
    const mat=light.material(vs,fs,{uCloseRock:this.close.center})
    for(let i=0;i<25;i++){
      const g=new T.InstancedBufferGeometry()
      g.index=base.medium;g.attributes={...base.attributes}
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
        shape.setXYZW(n,height,-angle+rng()*.39-.195,mossy?1:0,facies(u,v,tint)+tint+rng()*.18)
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
      this.close.update(eye,true,this.cells)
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
      const d=b.center.distanceToSquared(eye)
      mesh.visible=!!active&&d<((low?250:542)+b.radius)**2
      mesh.geometry.index=low||d>(280+b.radius)**2?this.base.coarse:this.base.medium
    }
    this.close.update(eye,low,this.cells)
  }
}
